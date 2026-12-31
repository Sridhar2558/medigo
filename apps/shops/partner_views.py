from django import forms
from django.shortcuts import render,redirect,get_object_or_404
from django.http import FileResponse,HttpResponse
from django.contrib import messages
from django.core.exceptions import PermissionDenied,ValidationError
from django.db import transaction
from django.db.models import F
from django.urls import reverse
from django.utils import timezone
from apps.core.services import *
from apps.core.ui import *
from apps.core.forms import ShopForm,DocumentForm,StaffForm
from apps.shops.models import *
from apps.medicines.models import *
from apps.subscriptions.models import *
from apps.analytics.models import ShopViewLog
from apps.reviews.models import Review
from apps.accounts.models import User
def shop_or_redirect(request,permission=None,owner=False,feature=None,active=False):
    shop=owned_shop(request,permission,owner)
    if not shop: return None,redirect('partner-register')
    s=entitlement(shop)
    if (active or feature) and not s: return None,render(request,'partner/feature_locked.html',{'title':'Access unavailable','description':'Your pharmacy needs approval and an active subscription for this feature.'},status=403)
    if feature and not term(s,feature): return None,render(request,'partner/feature_locked.html',{'title':'Feature not included','description':'Your current plan does not include this feature.'},status=403)
    return shop,None
@role('partner')
def register(request):
    if hasattr(request.user,'staff_membership'): raise PermissionDenied
    if request.user.shops.exists(): return redirect('partner-profile')
    form=ShopForm(request.POST or None,request.FILES or None)
    def save(f):
        obj=f.save(commit=False);obj.owner=request.user;obj.save();audit(request.user,'pharmacy_registered',obj.pk)
    return form_page(request,'Register your pharmacy',form,save,'partner-documents','Add your pharmacy details and submit supporting license documents on the next screen.')
@role('partner')
def profile(request):
    shop,r=shop_or_redirect(request,owner=True)
    if r:return r
    return render(request,'partner/pharmacy_profile.html',{'title':'Pharmacy profile','shop':shop,'history':shop.verification_history.order_by('-created')})
@role('partner')
def profile_edit(request):
    shop,r=shop_or_redirect(request,owner=True)
    if r:return r
    form=ShopForm(request.POST or None,request.FILES or None,instance=shop)
    def save(f):
        obj=f.save(commit=False)
        if obj.status=='suspended': raise ValidationError('Contact support to lift suspension.')
        obj.status='pending';obj.reason='Profile updated; re-verification required.';obj.save()
        VerificationHistory.objects.create(shop=obj,actor=request.user,status='pending',reason=obj.reason)
        audit(request.user,'pharmacy_profile_updated',obj.pk)
    return form_page(request,'Edit pharmacy profile',form,save,'partner-profile')
@role('partner')
def documents(request):
    shop,r=shop_or_redirect(request,owner=True)
    if r:return r
    return table(request,'License documents',['Document','Submitted'],[([d.label,d.created],[link('Download','document-download',d.pk)]) for d in shop.documents.all()],actions=[link('Upload document','partner-document-add'),link('Submit for verification','partner-submit')])
@role('partner')
def document_add(request):
    shop,r=shop_or_redirect(request,owner=True)
    if r:return r
    form=DocumentForm(request.POST or None,request.FILES or None)
    def save(f):
        if shop.status=='suspended': raise ValidationError('Contact support to lift suspension.')
        doc=f.save(commit=False);doc.shop=shop;doc.save()
        shop.status='pending';shop.save(update_fields=['status']);audit(request.user,'document_uploaded',doc.pk)
    return form_page(request,'Upload license document',form,save,'partner-documents')
@role('partner')
def submit(request):
    shop,r=shop_or_redirect(request,owner=True)
    if r:return r
    def save():
        if shop.status=='suspended': raise ValidationError('Contact support to lift suspension.')
        if not shop.documents.exists(): raise ValidationError('Upload a license document first.')
        shop.status='pending';shop.reason='Submitted for review';shop.save(update_fields=['status','reason'])
        VerificationHistory.objects.create(shop=shop,actor=request.user,status='pending',reason=shop.reason);audit(request.user,'verification_submitted',shop.pk)
    return confirm(request,'Submit pharmacy for verification','Our administration team will review your license and details.',save,'partner-profile')
@role('admin','partner')
def document_download(request,pk):
    d=get_object_or_404(LicenseDocument,pk=pk)
    if request.user.platform_role!='admin' and d.shop.owner_id!=request.user.pk: raise PermissionDenied
    audit(request.user,'document_accessed',d.pk)
    return FileResponse(d.document.open('rb'),as_attachment=True,filename=d.document.name.rsplit('/',1)[-1])
@role('partner')
def hours(request):
    shop,r=shop_or_redirect(request,owner=True)
    if r:return r
    return table(request,'Business hours',['Day','Opening','Closing','Closed'],[([h.get_day_display(),h.opens,h.closes,h.closed],[link('Edit','partner-hours-edit',h.pk)]) for h in shop.hours.order_by('day')],actions=[link('Add day','partner-hours-add'),link('Change open/closed status','partner-override')])
@role('partner')
def hours_edit(request,pk=None):
    shop,r=shop_or_redirect(request,owner=True)
    if r:return r
    obj=get_object_or_404(ShopHours,shop=shop,pk=pk) if pk else None
    return crud_form(request,'Weekly business hours',ShopHours,['day','opens','closes','closed'],'partner-hours',obj,lambda x:setattr(x,'shop',shop))
@role('partner')
def override(request):
    shop,r=shop_or_redirect(request,owner=True)
    if r:return r
    return crud_form(request,'Operational status',MedicalShop,['override'],'partner-hours',shop)
@role('partner')
def inventory(request):
    shop,r=shop_or_redirect(request,'inventory',active=True)
    if r:return r
    qs=shop.inventory.select_related('medicine').order_by('medicine__name')
    if request.GET.get('stock')=='low': qs=qs.filter(quantity__gt=0,quantity__lte=F('low_threshold'))
    if request.GET.get('stock')=='out': qs=qs.filter(quantity=0)
    ids=set(visible_inventory(shop).values_list('pk',flat=True))
    return table(request,'Medicine inventory',['Medicine','Quantity','Status','MRP (₹)','Price (₹)','Updated','Visible'],[([str(i.medicine),i.quantity,i.stock,i.mrp,i.price,i.updated,'Yes' if i.pk in ids and i.quantity else 'No'],[link('Edit','partner-inventory-edit',i.pk),link('Deactivate','partner-inventory-remove',i.pk)]) for i in qs],actions=[link('Add medicine','partner-inventory-add'),('Low stock',reverse('partner-inventory')+'?stock=low'),('Out of stock',reverse('partner-inventory')+'?stock=out')])
@role('partner')
def inventory_edit(request,pk=None):
    shop,r=shop_or_redirect(request,'inventory',active=True)
    if r:return r
    obj=get_object_or_404(ShopInventory,shop=shop,pk=pk) if pk else None
    if not obj and request.method=='GET' and not request.GET.get('medicine'):
        from apps.medicines.catalog_views import render_catalog
        return render_catalog(request,'add')
    selected = obj.medicine_id if obj else (request.POST.get('medicine') if request.method=='POST' else request.GET.get('medicine'))
    try:
        selected = int(selected)
        if not 0 < selected <= 2147483647: raise ValueError
    except (ValueError,TypeError):
        selected = None
    choices = MedicineMaster.objects.filter(pk=selected)
    if not obj:
        choices=choices.filter(active=True,discontinued=False)
        if request.method=='GET' and not choices.exists():
            messages.warning(request,'Select an active medicine from the catalog.')
            return redirect('partner-inventory-add')
    form=model_form(ShopInventory,['medicine','quantity','mrp','price','low_threshold','active'])(request.POST or None,instance=obj,initial={'medicine':selected})
    form.fields['medicine'].queryset=choices
    if obj: form.fields['medicine'].disabled=True
    form.fields['medicine'].help_text='Select the exact pack from the central catalog. Enter actual pharmacy prices below.'
    def save(f):
        MedicalShop.objects.select_for_update().get(pk=shop.pk)
        s=entitlement(shop)
        if not s: raise ValidationError('Subscription expired.')
        item=f.save(commit=False);item.shop=shop
        if item.active and not item.medicine.active: raise ValidationError('This medicine is inactive; deactivate the listing instead.')
        cap=term(s,'products')
        if item.active and cap is not None and shop.inventory.filter(active=True).exclude(pk=item.pk).count()>=cap: raise ValidationError('Your active product limit has been reached.')
        item.full_clean();item.save();audit(request.user,'inventory_updated' if obj else 'inventory_added',item.pk)
    return form_page(request,'Edit medicine listing' if obj else 'Add medicine listing',form,save,'partner-inventory')
@role('partner')
def inventory_remove(request,pk):
    shop,r=shop_or_redirect(request,'inventory',active=True)
    if r:return r
    obj=get_object_or_404(ShopInventory,shop=shop,pk=pk)
    def save(): obj.active=False;obj.save();audit(request.user,'inventory_deactivated',obj.pk)
    return confirm(request,'Deactivate listing',str(obj.medicine),save,'partner-inventory')
@role('partner')
def catalog(request):
    shop,r=shop_or_redirect(request,'inventory',active=True)
    if r:return r
    return table(request,'Catalog requests',['Medicine','Strength','Manufacturer','Status','Response'],[([x.name,x.strength,x.manufacturer,x.status,x.reason],[]) for x in CatalogRequest.objects.filter(shop=shop)],actions=[link('Request medicine','partner-catalog-add')])
@role('partner')
def catalog_add(request):
    shop,r=shop_or_redirect(request,'inventory',active=True)
    if r:return r
    return crud_form(request,'Request catalog addition',CatalogRequest,['name','strength','manufacturer','notes'],'partner-catalog',prepare=lambda x:setattr(x,'shop',shop))
@role('partner')
def offers(request):
    shop,r=shop_or_redirect(request,'offers',active=True)
    if r:return r
    valid=set(visible_offers(shop).values_list('pk',flat=True))
    return table(request,'Offers',['Title','Medicine','Discount %','Starts','Ends','Published'],[([o.title,o.medicine or 'Shop offer',o.discount,o.starts,o.ends,'Yes' if o.pk in valid else 'No'],[link('Edit','partner-offer-edit',o.pk),link('Deactivate','partner-offer-remove',o.pk)]) for o in shop.offers.all()],actions=[link('Create offer','partner-offer-add')])
@role('partner')
def offer_edit(request,pk=None):
    shop,r=shop_or_redirect(request,'offers',active=True)
    if r:return r
    obj=get_object_or_404(ShopOffer,shop=shop,pk=pk) if pk else None
    form=model_form(ShopOffer,['medicine','title','discount','starts','ends','terms','active'])(request.POST or None,instance=obj)
    form.fields['medicine'].queryset=MedicineMaster.objects.filter(listings__shop=shop,listings__active=True)
    def save(f):
        MedicalShop.objects.select_for_update().get(pk=shop.pk)
        s=entitlement(shop);item=f.save(commit=False);item.shop=shop
        if not s: raise ValidationError('Subscription expired.')
        cap=term(s,'offers')
        if item.active and item.ends>=timezone.localdate() and cap is not None and shop.offers.filter(active=True,ends__gte=timezone.localdate()).exclude(pk=item.pk).count()>=cap: raise ValidationError('Offer limit reached.')
        item.full_clean();item.save();audit(request.user,'offer_updated',item.pk)
    return form_page(request,'Create or edit offer',form,save,'partner-offers')
@role('partner')
def offer_remove(request,pk):
    shop,r=shop_or_redirect(request,'offers',active=True)
    if r:return r
    o=get_object_or_404(ShopOffer,shop=shop,pk=pk)
    def save(): o.active=False;o.save();audit(request.user,'offer_deactivated',pk)
    return confirm(request,'Deactivate offer',o.title,save,'partner-offers')
@role('partner')
def reviews(request):
    shop,r=shop_or_redirect(request,'reviews',active=True)
    if r:return r
    return table(request,'Customer reviews',['Rating','Comment','Reply','Updated'],[([x.rating,x.comment,x.reply,x.updated],[link('Reply','partner-review-reply',x.pk)]) for x in shop.reviews.filter(visible=True)])
@role('partner')
def reply(request,pk):
    shop,r=shop_or_redirect(request,'reviews',active=True)
    if r:return r
    obj=get_object_or_404(Review,shop=shop,pk=pk,visible=True)
    return crud_form(request,'Reply to review',Review,['reply'],'partner-reviews',obj)
@role('partner')
def analytics(request):
    shop,r=shop_or_redirect(request,owner=True,feature='analytics')
    if r:return r
    qs=ShopViewLog.objects.filter(shop=shop)
    start=request.GET.get('from');end=request.GET.get('to')
    from datetime import date
    try:
        if start: qs=qs.filter(created__date__gte=date.fromisoformat(start))
        if end: qs=qs.filter(created__date__lte=date.fromisoformat(end))
    except ValueError: messages.error(request,'Invalid date filter.')
    from django.db.models import Count
    rows=list(qs.values('action').annotate(total=Count('pk')).order_by('action'))
    return render(request,'partner/analytics.html',{'title':'Pharmacy analytics','stats':[(r['action'].title(),r['total']) for r in rows],'chart':rows})
@role('partner')
def staff(request):
    shop,r=shop_or_redirect(request,owner=True,active=True)
    if r:return r
    base=account_shop(shop)
    return table(request,'Staff accounts',['Username','Assigned shop','Active','Inventory','Offers','Reviews'],[([s.user.username,s.shop.name,s.active,s.inventory,s.offers,s.reviews],[link('Change permissions','partner-staff-edit',s.pk),link('Revoke / restore','partner-staff-toggle',s.pk)]) for s in ShopStaff.objects.filter(shop__owner=request.user)],actions=[link('Create staff account','partner-staff-add')],description=f'Staff limit: {term(entitlement(shop),"staff") if term(entitlement(shop),"staff") is not None else "Unlimited"}')
@role('partner')
def staff_add(request):
    shop,r=shop_or_redirect(request,owner=True,active=True)
    if r:return r
    form=StaffForm(request.POST or None)
    def save(f):
        base=MedicalShop.objects.select_for_update().get(pk=account_shop(shop).pk)
        s=entitlement(shop)
        if not s: raise ValidationError('Subscription expired.')
        cap=term(s,'staff')
        if cap is not None and ShopStaff.objects.filter(shop__owner=request.user,active=True).count()>=cap: raise ValidationError('Staff seat limit reached.')
        d=f.cleaned_data
        u=User.objects.create_user(username=d['username'],email=d['email'],password=d['password'],role='partner')
        ShopStaff.objects.create(user=u,shop=shop,inventory=d['inventory'],offers=d['offers'],reviews=d['reviews'])
        audit(request.user,'staff_created',u.pk)
    return form_page(request,'Create staff account',form,save,'partner-staff','Share the temporary password privately with the staff member. They sign in using the staff login.')
@role('partner')
def staff_edit(request,pk):
    shop,r=shop_or_redirect(request,owner=True,active=True)
    if r:return r
    obj=get_object_or_404(ShopStaff,shop__owner=request.user,pk=pk)
    form=model_form(ShopStaff,['shop','inventory','offers','reviews'])(request.POST or None,instance=obj)
    form.fields['shop'].queryset=request.user.shops.all()
    def save(f): f.save();audit(request.user,'staff_permissions_updated',obj.pk)
    return form_page(request,'Staff permissions',form,save,'partner-staff')
@role('partner')
def staff_toggle(request,pk):
    shop,r=shop_or_redirect(request,owner=True,active=True)
    if r:return r
    obj=get_object_or_404(ShopStaff,shop__owner=request.user,pk=pk)
    def save():
        MedicalShop.objects.select_for_update().get(pk=account_shop(shop).pk)
        cap=term(entitlement(shop),'staff')
        if not obj.active and cap is not None and ShopStaff.objects.filter(shop__owner=request.user,active=True).count()>=cap: raise ValidationError('Staff cap reached.')
        obj.active=not obj.active;obj.save();audit(request.user,'staff_access_changed',obj.pk)
    return confirm(request,'Change staff access',obj.user.username,save,'partner-staff')
@role('partner')
def branches(request):
    shop,r=shop_or_redirect(request,owner=True)
    if r:return r
    return table(request,'Pharmacies & branches',['Name','City','Verification'],[([s.name,s.city,s.status],[link('Switch workspace','partner-branch-switch',s.pk)]) for s in request.user.shops.all()],actions=[link('Register branch','partner-branch-add')])
@role('partner')
def branch_add(request):
    shop,r=shop_or_redirect(request,owner=True,active=True)
    if r:return r
    base=account_shop(shop)
    form=ShopForm(request.POST or None,request.FILES or None)
    def save(f):
        MedicalShop.objects.select_for_update().get(pk=base.pk)
        cap=term(entitlement(shop),'branches')
        if cap is not None and base.branches.count()+1>=cap: raise ValidationError('Branch limit reached. Contact support for Enterprise.')
        obj=f.save(commit=False);obj.owner=request.user;obj.parent=base;obj.save();request.session['shop']=obj.pk;audit(request.user,'branch_registered',obj.pk)
    return form_page(request,'Register a branch',form,save,'partner-documents')
@role('partner')
def branch_switch(request,pk):
    s=get_object_or_404(MedicalShop,owner=request.user,pk=pk)
    def save(): request.session['shop']=s.pk;audit(request.user,'branch_switched',s.pk)
    return confirm(request,'Switch workspace',s.name,save,'dashboard')
@role('partner')
def demand(request):
    shop,r=shop_or_redirect(request,owner=True,feature='demand')
    if r:return r
    from apps.analytics.models import MedicineDemand
    from django.db.models import Sum
    data=MedicineDemand.objects.filter(shop=shop).values('medicine__name','medicine__strength').annotate(total=Sum('count')).order_by('-total')
    return table(request,'Medicine demand insights',['Medicine','Strength','Matching searches'],[([x['medicine__name'],x['medicine__strength'],x['total']],[]) for x in data],description='Aggregated matching searches only; no customer identity or precise search history.')
@role('partner')
def integration(request):
    shop,r=shop_or_redirect(request,owner=True,feature='api_access')
    if r:return r
    keys=IntegrationKey.objects.filter(shop=shop).order_by('-created')
    token=request.session.pop('new_integration_key',None)
    return render(request,'partner/integration_settings.html',{'title':'Integration settings','keys':keys,'token':token})
@role('partner')
def integration_create(request):
    import secrets,hashlib
    shop,r=shop_or_redirect(request,owner=True,feature='api_access')
    if r:return r
    class KeyForm(forms.Form): label=forms.CharField(max_length=100)
    f=KeyForm(request.POST or None)
    def save(form):
        token='mdg_'+secrets.token_urlsafe(36)
        k=IntegrationKey.objects.create(shop=shop,label=form.cleaned_data['label'],prefix=token[:12],digest=hashlib.sha256(token.encode()).hexdigest())
        request.session['new_integration_key']=token;audit(request.user,'integration_key_created',k.pk)
    return form_page(request,'Generate integration credential',f,save,'partner-integration','This credential grants read-only access to the selected pharmacy inventory. Copy it once and store securely.')
@role('partner')
def integration_revoke(request,pk):
    shop,r=shop_or_redirect(request,owner=True,feature='api_access')
    if r:return r
    k=get_object_or_404(IntegrationKey,shop=shop,pk=pk)
    def save():k.active=False;k.save(update_fields=['active']);audit(request.user,'integration_key_revoked',pk)
    return confirm(request,'Revoke integration credential',k.label,save,'partner-integration')
def integration_inventory(request):
    import hashlib
    from django.http import JsonResponse
    if request.method!='GET':return JsonResponse({'error':'Read only'},status=405)
    auth=request.headers.get('Authorization','')
    if not auth.startswith('Bearer '):return JsonResponse({'error':'Unauthorized'},status=401)
    digest=hashlib.sha256(auth[7:].encode()).hexdigest()
    k=IntegrationKey.objects.select_related('shop').filter(digest=digest,active=True).first()
    if not k:return JsonResponse({'error':'Unauthorized'},status=401)
    s=entitlement(k.shop)
    if not s or not term(s,'api_access'):return JsonResponse({'error':'Access unavailable'},status=403)
    data=list(visible_inventory(k.shop).values('medicine_id','medicine__name','medicine__strength','quantity','mrp','price','updated')[:10000])
    audit(k.shop.owner,'integration_inventory_read',k.pk)
    return JsonResponse({'shop':k.shop.name,'inventory':data})
