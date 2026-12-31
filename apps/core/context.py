from apps.notifications.models import Notification
from apps.core.services import owned_shop
NAV={
'admin':[('Overview','dashboard'),('Pharmacy approvals','admin-shops'),('Customers','admin-customers'),('Partners','admin-partners'),('Staff','admin-staff'),('Medicines','admin-medicines'),('Categories','admin-categories'),('Therapeutic classes','admin-classes'),('Catalog requests','admin-catalog'),('Plans','admin-plans'),('Subscriptions','admin-subscriptions'),('Payments','admin-payments'),('Inventory oversight','admin-inventory'),('Offer oversight','admin-offers'),('Reviews','admin-reviews'),('Reports','admin-reports'),('Analytics & exports','admin-analytics'),('Broadcasts','admin-broadcasts'),('Content','admin-content'),('Banners','admin-banners'),('Support','support'),('Dedicated managers','admin-managers'),('Audit log','admin-audit')],
'partner':[('Overview','dashboard'),('Pharmacy profile','partner-profile'),('Documents','partner-documents'),('Business hours','partner-hours'),('Inventory','partner-inventory'),('Excel import','partner-imports'),('Catalog requests','partner-catalog'),('Offers','partner-offers'),('Analytics','partner-analytics'),('Reviews','partner-reviews'),('Subscription','partner-subscription'),('Payments & receipts','partner-payments'),('Staff','partner-staff'),('Branches','partner-branches'),('Support','support')],
'customer':[('Discover','dashboard'),('Medicine search','customer-search'),('Medicine catalog','customer-catalog'),('Nearby pharmacies','customer-shops'),('Local offers','customer-offers'),('Saved pharmacies','customer-saved-shops'),('Saved medicines','customer-saved-medicines'),('Search history','customer-history'),('My reports','customer-reports'),('Support','support')]}
def navigation(request):
    if not request.user.is_authenticated: return {}
    u=request.user
    nav=NAV.get(u.platform_role,[])
    if u.platform_role=='partner' and hasattr(u,'staff_membership'):
        st=u.staff_membership
        allowed=['dashboard','support']+[name for name,permission in [('partner-inventory','inventory'),('partner-offers','offers'),('partner-reviews','reviews')] if getattr(st,permission)]
        nav=[item for item in nav if item[1] in allowed]
    return {'navigation':nav,'unread':Notification.objects.filter(user=u,read=False).count(),'role_name':{'admin':'Platform administration','partner':'Pharmacy workspace','customer':'Medicine discovery'}.get(u.platform_role)}
