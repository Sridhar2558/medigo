from django.core.exceptions import PermissionDenied,ValidationError
from django.utils import timezone
from django.db import transaction
from datetime import timedelta
from functools import wraps
from django.shortcuts import redirect,get_object_or_404
from django.contrib import messages
from apps.core.models import AuditLog
from apps.shops.models import MedicalShop
from apps.subscriptions.models import ShopSubscription,SubscriptionHistory
from apps.notifications.models import Notification
from apps.medicines.models import ShopInventory,ShopOffer
from math import radians,sin,cos,asin,sqrt
def audit(user,action,target='',**detail):
    AuditLog.objects.create(actor=user if user and user.is_authenticated else None,role=user.platform_role if user and user.is_authenticated else 'system',action=action,target=str(target)[:200],detail=detail)
def notify(user,title,body): return Notification.objects.create(user=user,title=title,body=body)
def role(*roles):
    def deco(fn):
        @wraps(fn)
        def wrapped(request,*a,**kw):
            if not request.user.is_authenticated: return redirect('login',role=roles[0])
            if request.user.platform_role not in roles: raise PermissionDenied
            return fn(request,*a,**kw)
        return wrapped
    return deco
def account_shop(shop): return shop.parent or shop
def entitlement(shop):
    base=account_shop(shop)
    try: s=base.subscription
    except ShopSubscription.DoesNotExist: return None
    if not s.eligible or base.status!='approved' or not base.owner.is_active or base.license_valid_until<timezone.localdate(): return None
    if shop.parent_id:
        cap=term(s,'branches')
        ids=list(base.branches.order_by('pk').values_list('pk',flat=True))
        if cap is not None and shop.pk not in ids[:max(0,cap-1)]: return None
    if shop.status!='approved' or shop.license_valid_until<timezone.localdate(): return None
    return s
def terms(plan):
    return {k:getattr(plan,k) for k in ('products','staff','branches','offers','analytics','bulk_import','demand','api_access')}
def term(s,key): return s.terms.get(key,getattr(s.plan,key))
@transaction.atomic
def activate(shop,plan,reason,duration=None,snapshot=None,extend=False):
    shop=MedicalShop.objects.select_for_update().get(pk=shop.pk)
    now=timezone.now()
    s=ShopSubscription.objects.filter(shop=shop).first()
    end=(max(now,s.ends) if extend and s else now)+timedelta(days=duration or plan.duration)
    used=(s.trial_used if s else False) or plan.code=='trial'
    s,_=ShopSubscription.objects.update_or_create(shop=shop,defaults=dict(plan=plan,started=now,ends=end,trial_used=used,cancelled=False,terms=snapshot or terms(plan)))
    SubscriptionHistory.objects.create(subscription=s,plan_name=plan.name,reason=reason,ends=end)
    return s
def owned_shop(request,permission=None,owner_only=False,active=False):
    u=request.user
    if hasattr(u,'staff_membership'):
        st=u.staff_membership; shop=st.shop
        s=entitlement(shop)
        if owner_only or not st.active or not s or (permission and not getattr(st,permission)): raise PermissionDenied
        ids=list(account_shop(shop).owner.shops.filter(staff__active=True).values_list('staff__id',flat=True).order_by('staff__id'))
        cap=term(s,'staff')
        if cap is not None and st.pk not in ids[:cap]: raise PermissionDenied
    else:
        shops=u.shops.all()
        shop=shops.filter(pk=request.session.get('shop')).first() or shops.filter(parent__isnull=True).first()
    if not shop: return None
    return shop
def visible_inventory(shop):
    s=entitlement(shop)
    qs=shop.inventory.filter(active=True,medicine__active=True).order_by('pk')
    if not s: return ShopInventory.objects.none()
    cap=term(s,'products')
    if cap is not None:
        qs=qs.filter(pk__in=list(qs.values_list('pk',flat=True)[:cap]))
    return qs
def visible_offers(shop):
    s=entitlement(shop)
    if not s: return ShopOffer.objects.none()
    today=timezone.localdate()
    qs=shop.offers.filter(active=True,starts__lte=today,ends__gte=today).order_by('pk')
    cap=term(s,'offers')
    return qs if cap is None else qs.filter(pk__in=list(qs.values_list('pk',flat=True)[:cap]))
def distance(lat,lon,shop):
    if None in (lat,lon,shop.latitude,shop.longitude): return None
    a,b,c,d=map(radians,[lat,lon,shop.latitude,shop.longitude])
    return 6371*2*asin(min(1,sqrt(sin((c-a)/2)**2+cos(a)*cos(c)*sin((d-b)/2)**2)))
def local_shops(user):
    shops=[]
    for shop in MedicalShop.objects.filter(status='approved',owner__is_active=True):
        if not entitlement(shop): continue
        km=distance(user.latitude,user.longitude,shop)
        if user.latitude is not None and user.longitude is not None:
            if km is None or km>min(user.radius,shop.radius): continue
        elif user.city or user.pin:
            if user.pin and shop.pin!=user.pin: continue
            if user.city and shop.city.casefold()!=user.city.casefold(): continue
        shop.km=round(km,1) if km is not None else None
        shops.append(shop)
    return shops
