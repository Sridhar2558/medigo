import csv
import tempfile
from pathlib import Path
from io import StringIO
from decimal import Decimal
from django.test import TestCase
from django.core.management import call_command, CommandError
from django.urls import reverse
from apps.accounts.models import User
from apps.core.models import AuditLog
from apps.medicines.models import MedicineMaster, MedicineSourceRecord, ShopInventory
from apps.medicines.management.commands.import_medicine_catalog import COLUMNS
from apps.medicines.catalog_views import catalog_query

def row(source_id, **changes):
    return dict(zip(COLUMNS,[str(source_id),'Fictional Tablet','12.50','FALSE','Example Labs','allopathy',
                'strip of 10 tablets','Example Salt (10mg)','','','Unreviewed clinical text','Unreviewed effects','{}'])) | changes

class CentralCatalogTests(TestCase):
    def run_import(self, rows, **kwargs):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'catalog.csv'
            with path.open('w',encoding='utf-8',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=COLUMNS);writer.writeheader();writer.writerows(rows)
            call_command('import_medicine_catalog',str(path),stdout=StringIO(),batch_size=1,**kwargs)

    def test_import_preserves_raw_and_pack_variants(self):
        self.run_import([row(1),row(2,pack_size_label='strip of 20 tablets'),row(3,Is_discontinued='TRUE',name='Different product')])
        self.assertEqual(MedicineSourceRecord.objects.count(),3)
        self.assertEqual(MedicineMaster.objects.count(),3)
        med=MedicineSourceRecord.objects.get(pk=1).medicine
        self.assertEqual(med.pack_size,'strip of 10 tablets')
        self.assertEqual(med.reference_price,Decimal('12.50'))
        self.assertEqual(med.composition,'Example Salt (10mg)')
        self.assertEqual(med.strength,'10mg')
        self.assertEqual(med.description,'')
        self.assertEqual(MedicineSourceRecord.objects.get(pk=1).data['medicine_desc'],'Unreviewed clinical text')
        self.assertFalse(MedicineSourceRecord.objects.get(pk=3).medicine.active)
        self.assertEqual(ShopInventory.objects.count(),0)
        self.assertTrue(AuditLog.objects.filter(action='central_medicine_catalog_import').exists())

    def test_reimport_and_duplicate_conflicts(self):
        rows=[row(1),row(2,price='20',Is_discontinued='TRUE')]
        self.run_import(rows);self.run_import(rows)
        self.assertEqual(MedicineMaster.objects.count(),1)
        self.assertEqual(MedicineSourceRecord.objects.count(),2)
        med=MedicineMaster.objects.get()
        self.assertIsNone(med.reference_price)
        self.assertFalse(med.active)

    def test_rollback_on_changed_id_and_bad_row(self):
        self.run_import([row(1)])
        with self.assertRaises(CommandError):
            self.run_import([row(2,pack_size_label='strip of 20 tablets'),row(1,price='88')])
        self.assertEqual(MedicineSourceRecord.objects.count(),1)
        with self.assertRaises(CommandError):
            self.run_import([row(2),row(3,Is_discontinued='maybe')])
        self.assertEqual(MedicineSourceRecord.objects.count(),1)

    def test_dry_run_and_unknown_price(self):
        self.run_import([row(1,price='0')],dry_run=True)
        self.assertEqual(MedicineSourceRecord.objects.count(),0)
        self.run_import([row(1,price='0')])
        self.assertIsNone(MedicineMaster.objects.get().reference_price)

    def test_public_catalog_hides_clinical_data_and_discontinued(self):
        self.run_import([row(1),row(2,name='Discontinued Product',Is_discontinued='TRUE')])
        user=User.objects.create_user('catalog_customer',role='customer')
        self.client.force_login(user)
        page=self.client.get(reverse('customer-catalog'),{'q':'Example Salt'})
        self.assertContains(page,'Fictional Tablet')
        self.assertNotContains(page,'Unreviewed clinical text')
        self.assertNotContains(page,'Discontinued Product')
        med=MedicineSourceRecord.objects.get(pk=1).medicine
        self.assertEqual(self.client.get(reverse('admin-medicine-source',args=[med.pk])).status_code,403)
        self.assertEqual(catalog_query('1').first().pk,med.pk)
        self.client.force_login(User.objects.create_superuser('catalog_admin'))
        self.assertContains(self.client.get(reverse('admin-medicine-source',args=[med.pk])),'Unreviewed clinical text')

    def test_keeps_manual_catalog_entries(self):
        m=MedicineMaster.objects.create(name='Manual product',manufacturer='Example Labs')
        self.run_import([row(1)])
        self.assertTrue(MedicineMaster.objects.filter(pk=m.pk,name='Manual product').exists())
