from django.shortcuts import render,redirect,get_object_or_404
from django.db.models import Q,Avg,F
from django import forms
from django.urls import reverse
from django.contrib import messages
from django.views.decorators.http import require_POST
from apps.core.services import *
from apps.core.ui import *
from apps.medicines.models import *
from apps.analytics.models import *
from apps.favorites.models import *
from apps.reviews.models import *
from apps.accounts.models import User
def matched(q):
    if not q: return MedicineMaster.objects.filter(active=True)
    criteria=Q()
    for field in ('name','brand','generic','composition','strength','manufacturer','barcode'): criteria |= Q(**{field+'__icontains':q})
    return MedicineMaster.objects.filter(criteria,active=True)
@role('customer')
def search(request):
    q=request.GET.get('q','').strip()[:200]
    shops=local_shops(request.user)
    med=matched(q)
    rows=[]
    for s in shops:
        listings=visible_inventory(s).filter(medicine__in=med,quantity__gt=0).select_related('medicine')
        rating=s.reviews.filter(visible=True).aggregate(v=Avg('rating'))['v']
        for item in listings:
            item.km=s.km; item.rating=round(rating,1) if rating is not None else None; rows.append(item)
        if q and listings.exists():
            ShopViewLog.objects.create(shop=s,action='search')
            for item in listings:
                d,_=MedicineDemand.objects.get_or_create(shop=s,medicine=item.medicine,day=timezone.localdate())
                MedicineDemand.objects.filter(pk=d.pk).update(count=F('count')+1)
    if q: SearchLog.objects.create(user=request.user,query=q);audit(request.user,'medicine_search')
    sort=request.GET.get('sort','distance')
    if request.GET.get('stock')=='in': rows=[r for r in rows if r.quantity>r.low_threshold]
    if request.GET.get('stock')=='low': rows=[r for r in rows if r.quantity<=r.low_threshold]
    keys={'distance':lambda x:x.km if x.km is not None else 999999,'price':lambda x:x.price,'discount':lambda x:-x.discount,'rating':lambda x:-(x.rating or 0)}
    rows.sort(key=keys.get(sort,keys['distance']))
    from django.core.paginator import Paginator
    return render(request,'customer/search_results.html',dict(title='Medicine search',page=Paginator(rows,16).get_page(request.GET.get('page')),q=q,sort=sort,stock=request.GET.get('stock',''),suggestions=med[:8]))
@role('customer')
def medicine_detail(request,pk):
    med=get_object_or_404(MedicineMaster,pk=pk,active=True)
    rows=[]
    for s in local_shops(request.user):
        for i in visible_inventory(s).filter(medicine=med,quantity__gt=0):
            i.km=s.km; rows.append(i)
    rows.sort(key=lambda i:i.price)
    return render(request,'customer/medicine_detail.html',{'title':med.name+' '+med.strength,'medicine':med,'rows':rows,'saved':FavoriteMedicine.objects.filter(user=request.user,medicine=med).exists()})
@role('customer')
def shops(request):
    shops=local_shops(request.user)
    for s in shops: s.rating=s.reviews.filter(visible=True).aggregate(v=Avg('rating'))['v']
    q=request.GET.get('q','').lower()
    shops=[s for s in shops if q in (s.name+' '+s.city+' '+s.address).lower()]
    shops.sort(key=lambda s:s.km if s.km is not None else 999999)
    return render(request,'customer/nearby_pharmacies.html',{'title':'Nearby pharmacies','shops':shops,'q':q,'map_points':[{'name':s.name,'lat':s.latitude,'lon':s.longitude,'url':reverse('customer-shop',args=[s.pk])} for s in shops if s.latitude is not None and s.longitude is not None]})
def eligible_shop(pk):
    shop=get_object_or_404(MedicalShop,pk=pk)
    if not entitlement(shop): raise PermissionDenied
    return shop
@role('customer')
def shop_detail(request,pk):
    s=eligible_shop(pk)
    ShopViewLog.objects.create(shop=s,action='view')
    saved=FavoriteShop.objects.filter(user=request.user,shop=s).exists()
    return render(request,'customer/pharmacy_detail.html',{'title':s.name,'shop':s,'rows':visible_inventory(s).filter(quantity__gt=0).select_related('medicine'),'offers':visible_offers(s),'reviews':s.reviews.filter(visible=True),'saved':saved,'rating':s.reviews.filter(visible=True).aggregate(v=Avg('rating'))['v']})
@role('customer')
@require_POST
def track(request,pk,action):
    s=eligible_shop(pk)
    if action not in ('call','direction'): raise PermissionDenied
    ShopViewLog.objects.create(shop=s,action=action)
    if action=='call': return redirect('customer-shop',pk=pk) # phone displayed on detail; event logged
    from urllib.parse import urlencode
    destination=f'{s.latitude},{s.longitude}' if s.latitude is not None and s.longitude is not None else f'{s.address}, {s.city}, {s.state}, India'
    return redirect('https://www.google.com/maps/search/?'+urlencode({'api':1,'query':destination}))
@role('customer')
@require_POST
def save_shop(request,pk):
    s=get_object_or_404(MedicalShop,pk=pk)
    fav=FavoriteShop.objects.filter(user=request.user,shop=s)
    if fav.exists(): fav.delete()
    else:
        if not entitlement(s): raise PermissionDenied
        FavoriteShop.objects.create(user=request.user,shop=s)
    audit(request.user,'favorite_shop_changed',pk);return redirect('customer-saved-shops')
@role('customer')
@require_POST
def save_medicine(request,pk):
    med=get_object_or_404(MedicineMaster,pk=pk)
    fav=FavoriteMedicine.objects.filter(user=request.user,medicine=med)
    if fav.exists(): fav.delete()
    else: FavoriteMedicine.objects.create(user=request.user,medicine=med)
    audit(request.user,'favorite_medicine_changed',pk);return redirect('customer-saved-medicines')
@role('customer')
def saved_shops(request):
    return render(request,'customer/favorite_pharmacies.html',{'title':'Saved pharmacies','favorites':[(x, bool(entitlement(x.shop))) for x in FavoriteShop.objects.filter(user=request.user).select_related('shop')]})
@role('customer')
def saved_medicines(request):
    return render(request,'customer/favorite_medicines.html',{'title':'Saved medicines','favorites':FavoriteMedicine.objects.filter(user=request.user).select_related('medicine')})
@role('customer')
def history(request):
    from urllib.parse import urlencode
    return table(request,'Search history',['Search','Date'],[([s.query,s.created],[('Search again',reverse('customer-search')+'?'+urlencode({'q':s.query}))]) for s in SearchLog.objects.filter(user=request.user).order_by('-created')],actions=[link('Clear history','customer-history-clear')])
@role('customer')
def clear_history(request):
    def save(): SearchLog.objects.filter(user=request.user).delete();audit(request.user,'search_history_cleared')
    return confirm(request,'Clear search history','Permanently remove your past searches?',save,'customer-history')
@role('customer')
def offers(request):
    return render(request,'customer/offer_list.html',{'title':'Local offers','offers':[o for s in local_shops(request.user) for o in visible_offers(s)]})
@role('customer')
def review(request,pk):
    s=eligible_shop(pk)
    r=Review.objects.filter(user=request.user,shop=s).first()
    def prepare(obj): obj.user=request.user;obj.shop=s
    return crud_form(request,'Your pharmacy review',Review,['rating','comment'],reverse('customer-shop',args=[pk]),r,prepare)
@role('customer')
def report(request):
    form=model_form(ReportIncorrectData,['shop','medicine','kind','comment','review'])(request.POST or None,initial={'shop':request.GET.get('shop'),'medicine':request.GET.get('medicine'),'review':request.GET.get('review')})
    form.fields['shop'].queryset=MedicalShop.objects.filter(pk__in=[s.pk for s in local_shops(request.user)])
    form.fields['medicine'].queryset=MedicineMaster.objects.filter(active=True)
    form.fields['review'].queryset=Review.objects.filter(visible=True,shop__in=form.fields['shop'].queryset)
    def save(f):
        r=f.save(commit=False);r.user=request.user;r.save();audit(request.user,'report_created',r.pk)
    return form_page(request,'Report incorrect data',form,save,'customer-reports')
@role('customer')
def reports(request):
    return table(request,'My reports',['Type','Comment','Status','Resolution','Date'],[([r.get_kind_display(),r.comment,r.get_status_display(),r.resolution,r.created],[]) for r in ReportIncorrectData.objects.filter(user=request.user).order_by('-created')],actions=[link('New report','customer-report')])
