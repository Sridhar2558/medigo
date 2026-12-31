"""Import the supplied Indian medicine dataset into the central catalog."""
import csv
import hashlib
import json
import re
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from apps.core.services import audit
from apps.medicines.models import MedicineMaster, MedicineSourceRecord

COLUMNS = ['id','name','price','Is_discontinued','manufacturer_name','type','pack_size_label',
           'short_composition1','short_composition2','salt_composition','medicine_desc','side_effects','drug_interactions']

def norm(s):
    return ' '.join(s.casefold().split())

def parse(row, line):
    if set(row) != set(COLUMNS) or any(v is None for v in row.values()):
        raise ValueError(f'Line {line}: invalid column count')
    try:
        source_id = int(row['id'])
        if not 0 < source_id <= 2147483647:
            raise ValueError
    except ValueError:
        raise ValueError(f'Line {line}: invalid dataset ID') from None
    values = {k: v.strip() for k,v in row.items()}
    name, manufacturer, pack = (values[k] for k in ('name','manufacturer_name','pack_size_label'))
    composition = values['salt_composition'] or ' + '.join(values[k] for k in ('short_composition1','short_composition2') if values[k])
    kind = values['type']
    flag = values['Is_discontinued'].casefold()
    if flag not in ('true','false') or not name or not manufacturer:
        raise ValueError(f'Line {line}: invalid discontinued flag, name or manufacturer')
    discontinued = flag == 'true'
    price = None
    if values['price']:
        try:
            amount = Decimal(values['price'])
            if not amount.is_finite() or abs(amount) >= Decimal('100000000') or amount != amount.quantize(Decimal('0.01')):
                raise InvalidOperation
            if amount > 0:
                price = amount
        except InvalidOperation:
            raise ValueError(f'Line {line}: invalid price') from None
    # Derive only explicitly stated strengths; do not invent missing information.
    strengths = [x.strip() for x in re.findall(r'\(([^()]*)\)', composition)
                 if re.search(r'\d', x) and re.search(r'(?:mg|mcg|gm|ml|iu|%|units?|\bg\b)', x, re.I)]
    strength = ' + '.join(strengths)
    if len(strength) > 80:
        strength = ''  # the complete composition remains available
    formulation = ''
    match = re.search(r'\b(tablets?|capsules?|syrup|injection|cream|ointment|gel|drops?|suspension|solution|powder|spray|lotion|inhaler|patch(?:es)?|soap|shampoo|granules?|sachets?)\s*$', pack or name, re.I)
    if match:
        formulation = match.group(1).lower().capitalize()
    # Preserve pack and actual composition so different presentations cannot be merged.
    key = hashlib.sha256(json.dumps([norm(x) for x in (name,manufacturer,pack,composition,kind)],ensure_ascii=False).encode()).hexdigest()
    fields = dict(name=name,manufacturer=manufacturer,pack_size=pack,medicine_type=kind,composition=composition,
                  strength=strength,formulation=formulation,reference_price=price,
                  discontinued=discontinued,active=not discontinued,source_key=key)
    for k,v in fields.items():
        if isinstance(v,str) and len(v)>MedicineMaster._meta.get_field(k).max_length:
            raise ValueError(f'Line {line}: {k} exceeds maximum length')
    return source_id, row, fields

class Command(BaseCommand):
    help = 'Import central medicine CSV (no pharmacy inventory is created). Existing source IDs are immutable; reruns skip unchanged records.'

    def add_arguments(self, parser):
        parser.add_argument('csv_path', nargs='?', default=str(settings.BASE_DIR/'data'/'updated_indian_medicine_data.csv'))
        parser.add_argument('--dry-run', action='store_true', help='Validate the complete import in a transaction, then roll back.')
        parser.add_argument('--batch-size', type=int, default=1000)

    def handle(self, *args, **options):
        path = Path(options['csv_path'])
        size = options['batch_size']
        if not 1 <= size <= 2000:
            raise CommandError('Batch size must be 1–2000.')
        counts = Counter()
        seen = set()
        def flush(batch):
            old = MedicineSourceRecord.objects.in_bulk([x[0] for x in batch])
            pending = []
            for source_id, raw, fields in batch:
                if source_id in old:
                    if old[source_id].data != raw:
                        raise ValueError(f'Dataset ID {source_id} has changed. Reviewed update required; nothing committed.')
                    counts['unchanged'] += 1
                else:
                    pending.append((source_id, raw, fields))
            keys = {f['source_key'] for _,_,f in pending}
            masters = MedicineMaster.objects.in_bulk(keys,field_name='source_key')
            fresh, changed, links = {}, {}, []
            for source_id, raw, fields in pending:
                k = fields['source_key']
                med = masters.get(k) or fresh.get(k)
                if med is None:
                    med = MedicineMaster(**fields)
                    fresh[k] = med
                    counts['new_medicines'] += 1
                else:
                    counts['duplicate_products'] += 1
                    # Conflicting source prices are not a reliable reference; hide them.
                    if med.reference_price != fields['reference_price']:
                        med.reference_price = None
                    if fields['discontinued']:
                        med.discontinued = True
                        med.active = False
                    if med.pk:
                        changed[k] = med
                links.append((source_id,raw,med))
            MedicineMaster.objects.bulk_create(list(fresh.values()),batch_size=500)
            if changed:
                MedicineMaster.objects.bulk_update(list(changed.values()),['reference_price','discontinued','active'],batch_size=200)
            MedicineSourceRecord.objects.bulk_create([MedicineSourceRecord(source_id=i,data=r,medicine=m) for i,r,m in links],batch_size=500)
            counts['new_source_rows'] += len(links)
        try:
            with transaction.atomic(), path.open(encoding='utf-8-sig',newline='') as stream:
                reader = csv.DictReader(stream)
                if reader.fieldnames != COLUMNS:
                    raise ValueError('CSV columns do not match the supplied medicine dataset.')
                batch = []
                for row in reader:
                    parsed = parse(row,reader.line_num)
                    if parsed[0] in seen:
                        raise ValueError(f'Line {reader.line_num}: repeated dataset ID {parsed[0]}')
                    seen.add(parsed[0]); counts['rows'] += 1
                    counts['discontinued_rows'] += parsed[2]['discontinued']
                    counts['no_positive_price'] += parsed[2]['reference_price'] is None
                    batch.append(parsed)
                    if len(batch) >= size:
                        flush(batch); batch = []
                    if counts['rows'] % 50000 == 0:
                        self.stdout.write(f"Processed {counts['rows']:,} source rows…")
                if batch:
                    flush(batch)
                if not counts['rows']:
                    raise ValueError('The CSV has no medicine records.')
                if not options['dry_run']:
                    audit(None,'central_medicine_catalog_import',path.name,**dict(counts))
                else:
                    transaction.set_rollback(True)
        except (OSError, UnicodeError, csv.Error, ValueError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(('Dry run (no changes committed)' if options['dry_run'] else 'Import complete')+': '+', '.join(f'{k}={v:,}' for k,v in sorted(counts.items()))))
