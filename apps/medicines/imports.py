import csv,io,zipfile
from decimal import Decimal,InvalidOperation
from pathlib import Path
from django import forms
from django.http import HttpResponse
from django.shortcuts import render,redirect,get_object_or_404
from django.core.exceptions import ValidationError
from django.db import transaction
from django.contrib import messages
from apps.core.services import *
from apps.core.ui import *
from apps.shops.partner_views import shop_or_redirect
from apps.medicines.models import *
from openpyxl import load_workbook
COLUMNS=['medicine_id','quantity','mrp','price']
class Upload(forms.Form):
    document=forms.FileField(help_text='CSV or XLSX. Maximum 2 MB / 5,000 rows. Use the catalog IDs from the sample.')
def read_file(f):
    if f.size>2*1024*1024: raise ValidationError('File too large.')
    ext=Path(f.name).suffix.lower()
    try:
        if ext=='.csv':
            rows=list(csv.reader(io.StringIO(f.read().decode('utf-8-sig'))))
        elif ext=='.xlsx':
            z=zipfile.ZipFile(f)
            if sum(x.file_size for x in z.infolist())>20*1024*1024: raise ValidationError('Workbook expands beyond allowed size.')
            f.seek(0)
            wb=load_workbook(f,read_only=True,data_only=False)
            rows=[]
            for row in wb.active.iter_rows(values_only=True):
                if len(rows)>5001: raise ValidationError('Maximum 5,000 rows.')
                rows.append(list(row))
            wb.close()
        else: raise ValidationError('Use CSV or XLSX.')
    except (UnicodeError,csv.Error,zipfile.BadZipFile,ValueError,KeyError) as e: raise ValidationError('Invalid spreadsheet.') from e
    if not rows or list(rows[0])!=COLUMNS or len(rows)>5001: raise ValidationError('Use the sample columns exactly; maximum 5,000 rows.')
    return rows[1:]
def validate(rows):
    clean=[];errors=[];seen=set()
    for n,row in enumerate(rows,2):
        if not any(v is not None and v!='' for v in row): continue
        try:
            if len(row)!=4: raise ValueError('Expected four columns.')
            medid=int(str(row[0]));qty=int(str(row[1]));mrp=Decimal(str(row[2]));price=Decimal(str(row[3]))
            if not MedicineMaster.objects.filter(pk=medid,active=True).exists(): raise ValueError('Unknown or inactive medicine ID.')
            if medid in seen: raise ValueError('Duplicate medicine ID.')
            if qty<0 or qty>2147483647 or not mrp.is_finite() or not price.is_finite() or not (0<price<=mrp<Decimal('100000000')) or mrp.as_tuple().exponent< -2 or price.as_tuple().exponent< -2: raise ValueError('Invalid quantity or prices.')
            seen.add(medid);clean.append({'medicine_id':medid,'quantity':qty,'mrp':str(mrp),'price':str(price)})
        except (ValueError,TypeError,InvalidOperation) as exc: errors.append(f'Row {n}: {exc}')
    if not clean and not errors: errors.append('No inventory rows supplied.')
    return clean,errors
@role('partner')
def imports(request):
    shop,r=shop_or_redirect(request,'inventory',feature='bulk_import')
    if r:return r
    return table(request,'Spreadsheet imports',['File','Valid rows','Errors','Status','Date'],[([b.filename,len(b.rows),len(b.errors),b.status,b.created],[link('View','partner-import-preview',b.pk)]) for b in ImportBatch.objects.filter(shop=shop).order_by('-created')],actions=[link('Upload spreadsheet','partner-import-upload'),link('Download sample','partner-import-sample'),link('Catalog IDs','partner-import-catalog')])
@role('partner')
def sample(request):
    shop,r=shop_or_redirect(request,'inventory',feature='bulk_import')
    if r:return r
    response=HttpResponse(content_type='text/csv');response['Content-Disposition']='attachment; filename="medigo_inventory.csv"'
    writer=csv.writer(response);writer.writerow(COLUMNS)
    return response
@role('partner')
def catalog_ids(request):
    shop,r=shop_or_redirect(request,'inventory',feature='bulk_import')
    if r:return r
    return table(request,'Medicine catalog IDs',['Medicine ID','Medicine','Strength','Manufacturer'],[([m.pk,m.name,m.strength,m.manufacturer],[]) for m in MedicineMaster.objects.filter(active=True)])
@role('partner')
def upload(request):
    shop,r=shop_or_redirect(request,'inventory',feature='bulk_import')
    if r:return r
    form=Upload(request.POST or None,request.FILES or None)
    if request.method=='POST' and form.is_valid():
        f=form.cleaned_data['document']
        try: rows,errors=validate(read_file(f))
        except ValidationError as e: form.add_error('document',e)
        else:
            b=ImportBatch.objects.create(shop=shop,filename=f.name,rows=rows,errors=errors);audit(request.user,'import_preview',b.pk);return redirect('partner-import-preview',pk=b.pk)
    return render(request,'layouts/form.html',{'title':'Upload inventory spreadsheet','form':form})
@role('partner')
def preview(request,pk):
    shop,r=shop_or_redirect(request,'inventory',feature='bulk_import')
    if r:return r
    batch=get_object_or_404(ImportBatch,shop=shop,pk=pk)
    if request.method=='POST':
        try:
            with transaction.atomic():
                MedicalShop.objects.select_for_update().get(pk=shop.pk)
                batch=ImportBatch.objects.select_for_update().get(pk=pk)
                if batch.status!='preview' or batch.errors: raise ValidationError('Only a valid, unused preview can be imported.')
                s=entitlement(shop)
                if not s or not term(s,'bulk_import'): raise ValidationError('Subscription no longer eligible.')
                meds=set(shop.inventory.filter(active=True).values_list('medicine_id',flat=True))
                cap=term(s,'products')
                if cap is not None and len(meds|{r['medicine_id'] for r in batch.rows})>cap: raise ValidationError('Product cap exceeded.')
                for row in batch.rows:
                    medicine=get_object_or_404(MedicineMaster,pk=row['medicine_id'],active=True)
                    obj=shop.inventory.filter(medicine=medicine).first() or ShopInventory(shop=shop,medicine=medicine)
                    obj.quantity=row['quantity'];obj.mrp=Decimal(row['mrp']);obj.price=Decimal(row['price']);obj.active=True;obj.full_clean();obj.save()
                batch.status='imported';batch.save(update_fields=['status']);audit(request.user,'inventory_imported',batch.pk,count=len(batch.rows))
            messages.success(request,'All rows imported successfully.');return redirect('partner-imports')
        except ValidationError as e: messages.error(request,'; '.join(e.messages))
    return render(request,'partner/import_preview.html',{'title':'Inventory import preview','batch':batch})
@role('partner')
def errors(request,pk):
    shop,r=shop_or_redirect(request,'inventory',feature='bulk_import')
    if r:return r
    b=get_object_or_404(ImportBatch,shop=shop,pk=pk)
    response=HttpResponse(content_type='text/csv');response['Content-Disposition']='attachment; filename="import_errors.csv"'
    w=csv.writer(response);w.writerow(['Error']); w.writerows([[e] for e in b.errors]);return response
