from django import forms
from django.shortcuts import render,redirect,get_object_or_404
from django.urls import reverse
from django.http import HttpResponse
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum,Count
from django.utils import timezone
from datetime import timedelta,date
from apps.core.services import *
from apps.core.ui import *
from apps.core.models import *
from apps.accounts.models import User
from apps.shops.models import *
from apps.medicines.models import *
from apps.subscriptions.models import *
from apps.payments.models import *
from apps.reviews.models import *
from apps.notifications.models import *
from apps.analytics.models import *
@role('admin')
def shops(request):
    qs=MedicalShop.objects.all().order_by('-created')
    status=request.GET.get('status')
    if status in dict(MedicalShop.STATUS): qs=qs.filter(status=status)
    return table(request,'Pharmacy verification',['Name','Owner','City','License','Status','Submitted'],[([s.name,s.owner_name,s.city,s.license_number,s.get_status_display(),s.created],[link('Review','admin-shop',s.pk)]) for s in qs],actions=[(x.title(),reverse('admin-shops')+'?status='+x) for x in dict(MedicalShop.STATUS)])
@role('admin')
def shop(request,pk):
    s=get_object_or_404(MedicalShop,pk=pk)
    return render(request,'platform_admin/pharmacy_detail.html',{'title':s.name,'shop':s,'history':s.verification_history.order_by('-created'),'documents':s.documents.all()})
class Decision(forms.Form):
    status=forms.ChoiceField(choices=MedicalShop.STATUS)
    reason=forms.CharField(widget=forms.Textarea)
@role('admin')
def decision(request,pk):
    s=get_object_or_404(MedicalShop,pk=pk)
    form=Decision(request.POST or None,initial={'status':s.status})
    def save(f):
        s=MedicalShop.objects.select_for_update().get(pk=pk)
        before=s.status;status=f.cleaned_data['status'];reason=f.cleaned_data['reason']
        if status=='approved' and (not s.documents.exists() or s.license_valid_until<timezone.localdate()): raise ValidationError('A current license and supporting document are required.')
        if status=='approved' and s.parent_id and not entitlement(s.parent): raise ValidationError('Parent pharmacy is not eligible.')
        s.status=status;s.reason=reason;s.save(update_fields=['status','reason'])
        VerificationHistory.objects.create(shop=s,actor=request.user,status=status,reason=reason)
        if status=='approved' and not s.parent_id and not ShopSubscription.objects.filter(shop=s).exists():
            trial=SubscriptionPlan.objects.filter(code='trial',active=True).first()
            if trial: activate(s,trial,'Initial approval trial')
        notify(s.owner,'Pharmacy verification: '+status.title(),reason);audit(request.user,'pharmacy_verification',s.pk,before=before,after=status,reason=reason)
    return form_page(request,'Pharmacy verification decision',form,save,reverse('admin-shop',args=[pk]))
@role('admin')
def accounts(request,kind):
    qs=User.objects.filter(role=kind,is_superuser=False)
    return table(request,'Customers' if kind=='customer' else 'Pharmacy partners',['Username','Name','Mobile verified','Active','Joined'],[([u.username,u.get_full_name(),u.verified,u.is_active,u.date_joined],[link('Manage','admin-account',u.pk),link('Change access','admin-account-toggle',u.pk)]) for u in qs])
@role('admin')
def account(request,pk):
    u=get_object_or_404(User,pk=pk,is_superuser=False)
    return crud_form(request,'Manage account',User,['first_name','last_name','email','is_active'],'admin-customers' if u.role=='customer' else 'admin-partners',u)
@role('admin')
def account_toggle(request,pk):
    u=get_object_or_404(User,pk=pk,is_superuser=False)
    def save(): u.is_active=not u.is_active;u.save(update_fields=['is_active']);audit(request.user,'account_access_changed',u.pk,active=u.is_active)
    return confirm(request,'Change account access',u.username,save,'admin-customers' if u.role=='customer' else 'admin-partners')
@role('admin')
def staff(request):
    return table(request,'Delegated staff',['User','Pharmacy','Inventory','Offers','Reviews','Active'],[([s.user.username,s.shop.name,s.inventory,s.offers,s.reviews,s.active],[link('Account','admin-account',s.user_id)]) for s in ShopStaff.objects.all()])
REGISTRY={
'medicines':(MedicineMaster,['name','brand','generic','composition','strength','formulation','manufacturer','barcode','pack_size','medicine_type','reference_price','category','therapeutic_class','description','prescription_required','image','active'],['name','strength','manufacturer','active'],'Medicine catalog'),
'categories':(Category,['name'],['name'],'Categories'),
'classes':(TherapeuticClass,['name'],['name'],'Therapeutic classes'),
'plans':(SubscriptionPlan,['code','name','description','price','duration','products','staff','branches','offers','analytics','bulk_import','demand','api_access','active'],['name','price','duration','products','staff','active'],'Subscription plans'),
'content':(ContentPage,['slug','title','body','published'],['title','slug','published'],'Public content'),
'banners':(Banner,['title','body','starts','ends','active'],['title','starts','ends','active'],'Homepage announcements')}
@role('admin')
def registry(request,kind):
    if kind=='medicines':
        from apps.medicines.catalog_views import render_catalog
        return render_catalog(request,'admin')
    model,fields,cols,title=REGISTRY[kind]
    return table(request,title,[x.replace('_',' ').title() for x in cols],[([getattr(o,c) for c in cols],[link('Edit','admin-record-edit',kind,o.pk)]) for o in model.objects.all()],actions=[link('Add record','admin-record-add',kind)])
@role('admin')
def registry_edit(request,kind,pk=None):
    if kind not in REGISTRY: raise PermissionDenied
    model,fields,cols,title=REGISTRY[kind]
    obj=get_object_or_404(model,pk=pk) if pk else None
    if kind=='plans' and obj: fields=[f for f in fields if f!='code']
    return crud_form(request,'Edit '+title if obj else 'Add '+title,model,fields,'admin-'+kind,obj)
@role('admin')
def catalog(request):
    return table(request,'Catalog requests',['Pharmacy','Medicine','Strength','Manufacturer','Status'],[([r.shop.name,r.name,r.strength,r.manufacturer,r.status],[link('Review','admin-catalog-edit',r.pk)]) for r in CatalogRequest.objects.all()])
@role('admin')
def catalog_edit(request,pk):
    r=get_object_or_404(CatalogRequest,pk=pk)
    f=model_form(CatalogRequest,['status','reason'])(request.POST or None,instance=r)
    def save(form): form.save();notify(r.shop.owner,'Catalog request '+r.status,r.reason);audit(request.user,'catalog_request_decision',r.pk)
    return form_page(request,r.name,f,save,'admin-catalog','To approve, add the exact medicine identity to the catalog first.')
@role('admin')
def subscriptions(request):
    return table(request,'Subscriptions',['Shop','Plan','Ends','Access','Remaining days'],[([s.shop.name,s.plan.name,s.ends,'Active' if s.eligible else 'Expired',s.days_left],[link('Manage','admin-subscription-edit',s.pk)]) for s in ShopSubscription.objects.select_related('shop','plan')],actions=[link('Manual adjustment','admin-subscription-create')])
class Adjustment(forms.Form):
    shop=forms.ModelChoiceField(queryset=MedicalShop.objects.filter(parent__isnull=True,status='approved'))
    plan=forms.ModelChoiceField(queryset=SubscriptionPlan.objects.exclude(code='trial'))
    days=forms.IntegerField(min_value=1,max_value=3650)
    reason=forms.CharField(widget=forms.Textarea)
    cancel=forms.BooleanField(required=False,help_text='Cancel existing access instead of extending it.')
@role('admin')
def subscription_edit(request,pk=None):
    s=get_object_or_404(ShopSubscription,pk=pk) if pk else None
    f=Adjustment(request.POST or None,initial={'shop':s.shop,'plan':s.plan_id,'days':30} if s else {})
    if s:f.fields['shop'].disabled=True
    def save(form):
        d=form.cleaned_data
        if d['cancel']:
            sub=ShopSubscription.objects.select_for_update().filter(shop=d['shop']).first()
            if not sub: raise ValidationError('No subscription to cancel.')
            sub.cancelled=True;sub.save(update_fields=['cancelled']);SubscriptionHistory.objects.create(subscription=sub,plan_name=sub.plan.name,ends=sub.ends,reason=d['reason'])
        else: sub=activate(d['shop'],d['plan'],'Admin adjustment: '+d['reason'],duration=d['days'],extend=True)
        audit(request.user,'subscription_override',sub.pk,reason=d['reason']);notify(d['shop'].owner,'Subscription adjustment',d['reason'])
    return form_page(request,'Audited subscription adjustment',f,save,'admin-subscriptions','This does not create a payment or receipt.')
@role('admin')
def payments(request):
    return table(request,'Payment transactions',['Order','Pharmacy','Plan','Amount (₹)','Mode','Status','Date'],[([t.order_id,t.shop.name,t.plan_name,t.rupees,t.get_gateway_mode_display(),t.status,t.created],[link('Details','partner-payment',t.pk)]+([link('Receipt','receipt',t.pk)] if t.status=='paid' else [])) for t in PaymentTransaction.objects.all().order_by('-created')])
@role('admin')
def inventory(request):
    return table(request,'Inventory oversight',['Pharmacy','Medicine','Quantity','Price','Active'],[([i.shop.name,str(i.medicine),i.quantity,i.price,i.active],[link('Moderate','admin-inventory-moderate',i.pk)]) for i in ShopInventory.objects.select_related('shop','medicine')])
@role('admin')
def inventory_moderate(request,pk):
    i=get_object_or_404(ShopInventory,pk=pk)
    class Moderation(forms.Form): reason=forms.CharField(widget=forms.Textarea)
    f=Moderation(request.POST or None)
    def save(form): i.active=False;i.save();notify(i.shop.owner,'Listing moderated',form.cleaned_data['reason']);audit(request.user,'inventory_moderated',pk,reason=form.cleaned_data['reason'])
    return form_page(request,'Deactivate inaccurate listing',f,save,'admin-inventory')
@role('admin')
def offers(request):
    return table(request,'Offer oversight',['Pharmacy','Offer','Discount','Active','Ends'],[([o.shop.name,o.title,o.discount,o.active,o.ends],[link('Moderate','admin-offer-moderate',o.pk)]) for o in ShopOffer.objects.all()])
@role('admin')
def offer_moderate(request,pk):
    o=get_object_or_404(ShopOffer,pk=pk)
    class Moderation(forms.Form): reason=forms.CharField(widget=forms.Textarea)
    f=Moderation(request.POST or None)
    def save(form): o.active=False;o.save();notify(o.shop.owner,'Offer moderated',form.cleaned_data['reason']);audit(request.user,'offer_moderated',pk,reason=form.cleaned_data['reason'])
    return form_page(request,'Deactivate offer',f,save,'admin-offers')
@role('admin')
def reviews(request):
    return table(request,'Review moderation',['Shop','Rating','Comment','Reply','Visible'],[([r.shop.name,r.rating,r.comment,r.reply,r.visible],[link('Moderate','admin-review-edit',r.pk)]) for r in Review.objects.all()])
@role('admin')
def review_edit(request,pk):
    r=get_object_or_404(Review,pk=pk)
    class Moderation(forms.Form):
        visible=forms.BooleanField(required=False,initial=r.visible)
        reason=forms.CharField(widget=forms.Textarea)
    f=Moderation(request.POST or None)
    def save(form): r.visible=form.cleaned_data['visible'];r.save();notify(r.user,'Review moderation',form.cleaned_data['reason']);audit(request.user,'review_moderated',pk,reason=form.cleaned_data['reason'])
    return form_page(request,'Review moderation',f,save,'admin-reviews')
@role('admin')
def reports(request):
    return table(request,'Data reports',['Shop','Medicine','Type','Comment','Status','Date'],[([r.shop or '—',r.medicine or '—',r.kind,r.comment,r.status,r.created],[link('Resolve','admin-report-edit',r.pk)]) for r in ReportIncorrectData.objects.all()])
@role('admin')
def report_edit(request,pk):
    r=get_object_or_404(ReportIncorrectData,pk=pk)
    f=model_form(ReportIncorrectData,['status','resolution'])(request.POST or None,instance=r)
    def save(form):
        if not form.cleaned_data['resolution']: raise ValidationError('Enter a resolution or reason.')
        form.save();notify(r.user,'Report updated',r.resolution);audit(request.user,'report_resolved',r.pk)
    return form_page(request,'Resolve data report',f,save,'admin-reports')
@role('admin')
def broadcasts(request):
    return table(request,'Notification broadcasts',['Title','Audience','Recipients','Sent'],[([b.title,b.get_audience_display(),b.sent_count,b.created],[]) for b in NotificationBroadcast.objects.all().order_by('-created')],actions=[link('Compose broadcast','admin-broadcast-add')])
@role('admin')
def broadcast_add(request):
    f=model_form(NotificationBroadcast,['title','body','audience'])(request.POST or None)
    def save(form):
        b=form.save();qs=User.objects.filter(is_active=True)
        if b.audience!='all':qs=qs.filter(role=b.audience)
        users=list(qs);Notification.objects.bulk_create([Notification(user=u,title=b.title,body=b.body) for u in users])
        b.sent_count=len(users);b.save(update_fields=['sent_count']);audit(request.user,'broadcast_sent',b.pk,count=b.sent_count)
    return form_page(request,'Compose and send broadcast',f,save,'admin-broadcasts','Saving sends an in-app notification to the selected audience.')
@role('admin')
def audit_list(request):
    return table(request,'Audit log',['Time','Actor','Role','Action','Target','Detail'],[([a.created,a.actor or 'System',a.role,a.action,a.target,a.detail],[]) for a in AuditLog.objects.select_related('actor').order_by('-created')],actions=[link('Export audit CSV','admin-export','audit','csv')])
def report_data(kind):
    if kind=='audit': return ['Time','Role','Action','Target'],[[str(a.created),a.role,a.action,a.target] for a in AuditLog.objects.order_by('-created')]
    if kind=='payments': return ['Order','Plan','INR','Mode','Status','Date'],[[t.order_id,t.plan_name,t.rupees,t.get_gateway_mode_display(),t.status,str(t.created)] for t in PaymentTransaction.objects.all()]
    if kind=='shops': return ['Pharmacy','City','Status'],[[s.name,s.city,s.status] for s in MedicalShop.objects.all()]
    if kind=='inventory': return ['Shop','Medicine','Quantity','MRP','Price'],[[i.shop.name,str(i.medicine),i.quantity,float(i.mrp),float(i.price)] for i in ShopInventory.objects.select_related('shop','medicine')]
    if kind=='subscriptions':return ['Shop','Plan','Ends','Active'],[[s.shop.name,s.plan.name,str(s.ends),s.eligible] for s in ShopSubscription.objects.all()]
    if kind=='activity':return ['Action','Count'],[[x['action'],x['total']] for x in ShopViewLog.objects.values('action').annotate(total=Count('pk'))]
    raise PermissionDenied
@role('admin')
def analytics(request):
    rows=[('Pharmacies',MedicalShop.objects.count()),('Inventory',ShopInventory.objects.count()),('Searches',SearchLog.objects.count()),('Views',ShopViewLog.objects.count()),('Payments',PaymentTransaction.objects.filter(status='paid').count())]
    return render(request,'platform_admin/analytics.html',{'title':'Reports & analytics','stats':rows,'kinds':['shops','inventory','subscriptions','payments','activity','audit']})
@role('admin')
def export(request,kind,fmt):
    import csv,io
    from openpyxl import Workbook
    from reportlab.platypus import SimpleDocTemplate,Table,TableStyle,Paragraph
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape,A4
    from reportlab.lib.styles import getSampleStyleSheet
    from xml.sax.saxutils import escape
    headers,rows=report_data(kind)
    def safe(v): return "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','\t','\r')) else v
    rows=[[safe(v) for v in r] for r in rows];audit(request.user,'data_export',kind,format=fmt)
    if fmt=='csv':
        r=HttpResponse(content_type='text/csv');w=csv.writer(r);w.writerow(headers);w.writerows(rows)
    elif fmt=='xlsx':
        buf=io.BytesIO();wb=Workbook();ws=wb.active;ws.append(headers)
        for row in rows:ws.append(row)
        wb.save(buf);r=HttpResponse(buf.getvalue(),content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    elif fmt=='pdf':
        buf=io.BytesIO();styles=getSampleStyleSheet();style=styles['BodyText'];style.fontSize=8
        data=[[Paragraph(escape(str(v)),style) for v in row] for row in [headers]+rows]
        doc=SimpleDocTemplate(buf,pagesize=landscape(A4));t=Table(data,repeatRows=1,colWidths=[(landscape(A4)[0]-144)/len(headers)]*len(headers));t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.lightgrey),('GRID',(0,0),(-1,-1),0.3,colors.grey)]));doc.build([Paragraph('Medigo – '+kind,styles['Title']),t]);r=HttpResponse(buf.getvalue(),content_type='application/pdf')
    else:raise PermissionDenied
    r['Content-Disposition']=f'attachment; filename="medigo_{kind}.{fmt}"';return r
@role('admin')
def managers(request):
    return table(request,'Dedicated manager assignments',['Pharmacy','Assigned manager','Updated'],[([m.shop.name,m.manager.username,m.updated],[link('Edit assignment','admin-manager-edit',m.pk)]) for m in ManagerAssignment.objects.select_related('shop','manager')],actions=[link('Assign manager','admin-manager-add')])
@role('admin')
def manager_edit(request,pk=None):
    obj=get_object_or_404(ManagerAssignment,pk=pk) if pk else None
    f=model_form(ManagerAssignment,['shop','manager'])(request.POST or None,instance=obj)
    f.fields['manager'].queryset=User.objects.filter(is_superuser=True,is_active=True)
    f.fields['shop'].queryset=MedicalShop.objects.filter(pk__in=[s.shop_id for s in ShopSubscription.objects.filter(plan__code__in=['premium','enterprise']) if s.eligible])
    def save(form):
        m=form.save();audit(request.user,'dedicated_manager_assigned',m.pk)
        notify(m.shop.owner,'Dedicated manager assigned','You can contact your assigned manager through Support.')
    return form_page(request,'Assign dedicated manager',f,save,'admin-managers')
