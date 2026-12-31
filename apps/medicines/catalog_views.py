from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from apps.core.services import role
from apps.medicines.models import MedicineMaster, MedicineSourceRecord

def catalog_query(q, include_inactive=False):
    qs = MedicineMaster.objects.all()
    if not include_inactive:
        qs = qs.filter(active=True, discontinued=False)
    if q:
        criteria = Q()
        for field in ('name','brand','manufacturer','generic','composition','strength','barcode','pack_size'):
            criteria |= Q(**{field+'__icontains': q})
        if q.isascii() and q.isdigit() and len(q) <= 9:
            criteria |= Q(pk=int(q)) | Q(pk__in=MedicineSourceRecord.objects.filter(source_id=int(q)).values('medicine_id'))
        qs = qs.filter(criteria)
    return qs.order_by('name','pk')

def render_catalog(request, mode):
    q = request.GET.get('q','').strip()[:200]
    qs = catalog_query(q, include_inactive=mode=='admin')
    status = request.GET.get('status','') if mode=='admin' else ''
    if status=='active':
        qs=qs.filter(active=True)
    elif status=='discontinued':
        qs=qs.filter(discontinued=True)
    elif status=='inactive':
        qs=qs.filter(active=False)
    page = Paginator(qs.defer('description'),25).get_page(request.GET.get('page'))
    actions = []
    if mode=='admin':
        actions = [('Add record',reverse('admin-record-add',args=['medicines'])),
                   ('Catalog requests',reverse('admin-catalog'))]
    return render(request,'medicines/catalog.html',{'title':'Central medicine catalog','q':q,'page':page,'mode':mode,
        'status':status,'actions':actions})

@role('admin')
def source_details(request,pk):
    medicine=get_object_or_404(MedicineMaster,pk=pk)
    page=Paginator(medicine.source_records.order_by('source_id'),10).get_page(request.GET.get('page'))
    return render(request,'medicines/source_details.html',{'title':'Dataset source records','medicine':medicine,'page':page})

@role('customer')
def customer_catalog(request):
    return render_catalog(request,'customer')
