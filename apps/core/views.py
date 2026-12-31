from django.shortcuts import render,redirect,get_object_or_404
from django.contrib import messages
from django import forms
from django.db.models import Count,Sum
from django.urls import reverse
from django.views.decorators.http import require_POST
from apps.core.services import *
from apps.core.ui import *
from apps.core.models import *
from apps.accounts.models import User
from apps.notifications.models import Notification
from apps.medicines.models import *
from apps.analytics.models import *
from apps.payments.models import PaymentTransaction
from apps.reviews.models import ReportIncorrectData,Review
from apps.favorites.models import FavoriteShop,FavoriteMedicine
from apps.subscriptions.models import ShopSubscription
def home(request):
    pages=ContentPage.objects.filter(published=True)
    banners=Banner.objects.filter(active=True,starts__lte=timezone.localdate(),ends__gte=timezone.localdate())
    return render(request,'public/home.html',{'pages':pages,'banners':banners})
def content(request,slug):
    return render(request,'public/content.html',{'page':get_object_or_404(ContentPage,slug=slug,published=True)})
@role('admin','partner','customer')
def dashboard(request):
    u=request.user
    if u.platform_role=='customer':
        shops=local_shops(u)
        return render(request,'customer/dashboard.html',{'title':'Discover medicines','shops':shops[:6],'recent':SearchLog.objects.filter(user=u).order_by('-created')[:6],'offers':[o for s in shops for o in visible_offers(s)][:6], 'stats':[('Nearby pharmacies',len(shops)),('Saved pharmacies',FavoriteShop.objects.filter(user=u).count()),('Saved medicines',FavoriteMedicine.objects.filter(user=u).count())]})
    if u.platform_role=='partner':
        shop=owned_shop(request)
        if not shop: return redirect('partner-register')
        s=entitlement(shop)
        stats=[('Inventory items',shop.inventory.count()),('In stock',shop.inventory.filter(quantity__gt=0).count()),('Out of stock',shop.inventory.filter(quantity=0).count()),('Active offers',visible_offers(shop).count())]
        if s and term(s,'analytics'): stats.extend([('Profile views',ShopViewLog.objects.filter(shop=shop,action='view').count()),('Direction clicks',ShopViewLog.objects.filter(shop=shop,action='direction').count())])
        return render(request,'partner/dashboard.html',{'title':'Pharmacy overview','shop':shop,'subscription':s,'stats':stats,'staff':getattr(u,'staff_membership',None),'reviews':shop.reviews.filter(visible=True).order_by('-updated')[:5] if not hasattr(u,'staff_membership') or u.staff_membership.reviews else []})
    stats=[('Customers',User.objects.filter(role='customer').count()),('Partners',User.objects.filter(role='partner').count()),('Approved pharmacies',MedicalShop.objects.filter(status='approved').count()),('Pending verification',MedicalShop.objects.filter(status='pending').count()),('Catalog medicines',MedicineMaster.objects.count()),('Inventory listings',ShopInventory.objects.count()),('Searches',SearchLog.objects.count()),('Pharmacy views',ShopViewLog.objects.filter(action='view').count()),('Open reports',ReportIncorrectData.objects.filter(status='open').count()),('Support tickets',SupportTicket.objects.exclude(status='closed').count()),('Verified live receipts (₹)',(PaymentTransaction.objects.filter(status='paid',gateway_mode='live').aggregate(v=Sum('amount'))['v'] or 0)/100),('Active subscriptions',sum(s.eligible for s in ShopSubscription.objects.all()))]
    return render(request,'platform_admin/dashboard.html',{'title':'Platform overview','stats':stats,'pending':MedicalShop.objects.filter(status='pending')[:8],'events':AuditLog.objects.order_by('-created')[:8],'pharmacy_stats':[(status.title(),MedicalShop.objects.filter(status=status).count()) for status,_ in MedicalShop.STATUS]})
@role('admin','partner','customer')
def notifications(request):
    return table(request,'Notifications',['Subject','Message','Status','Date'],[([n.title,n.body,'Read' if n.read else 'Unread',n.created], [link('Open','notification',n.pk)]) for n in Notification.objects.filter(user=request.user).order_by('-created')],actions=[link('Mark all read','notifications-read')])
@role('admin','partner','customer')
def notification(request,pk):
    n=get_object_or_404(Notification,user=request.user,pk=pk)
    def save(): n.read=True;n.save(update_fields=['read']);audit(request.user,'notification_read',n.pk)
    return confirm(request,n.title,n.body,save,'notifications')
@role('admin','partner','customer')
def notifications_read(request):
    def save(): Notification.objects.filter(user=request.user,read=False).update(read=True);audit(request.user,'notifications_read')
    return confirm(request,'Mark notifications read','Mark all notifications as read?',save,'notifications')
@role('admin','partner','customer')
def support(request):
    qs=SupportTicket.objects.all() if request.user.platform_role=='admin' else SupportTicket.objects.filter(user=request.user)
    return table(request,'Support tickets',['Subject','Status','Priority','Opened'],[([t.subject,t.get_status_display(),t.get_priority_display(),t.created],[link('Open','support-detail',t.pk)]) for t in qs.order_by('-created')],actions=[] if request.user.platform_role=='admin' else [link('New ticket','support-new')])
class TicketForm(forms.Form):
    subject=forms.CharField(max_length=200)
    body=forms.CharField(widget=forms.Textarea)
@role('partner','customer')
def support_new(request):
    form=TicketForm(request.POST or None)
    def save(f):
        priority='normal'; assigned=None
        if request.user.platform_role=='partner':
            shop=owned_shop(request)
            if shop and not hasattr(request.user,'staff_membership'):
                s=entitlement(shop)
                if s and s.plan.code in ('premium','enterprise'):
                    priority='high'
                    m=ManagerAssignment.objects.filter(shop=account_shop(shop),manager__is_active=True).first()
                    if m: assigned=m.manager
        t=SupportTicket.objects.create(user=request.user,subject=f.cleaned_data['subject'],priority=priority,assigned=assigned)
        SupportMessage.objects.create(ticket=t,sender=request.user,body=f.cleaned_data['body'])
        audit(request.user,'ticket_created',t.pk)
    return form_page(request,'New support ticket',form,save,'support')
@role('admin','partner','customer')
def support_detail(request,pk):
    qs=SupportTicket.objects.all() if request.user.platform_role=='admin' else SupportTicket.objects.filter(user=request.user)
    t=get_object_or_404(qs,pk=pk)
    class Reply(forms.Form):
        body=forms.CharField(widget=forms.Textarea)
    form=Reply(request.POST or None)
    if request.user.platform_role=='admin':
        form.fields['status']=forms.ChoiceField(choices=SupportTicket._meta.get_field('status').choices,initial=t.status)
        form.fields['priority']=forms.ChoiceField(choices=SupportTicket._meta.get_field('priority').choices,initial=t.priority)
        form.fields['assigned']=forms.ModelChoiceField(queryset=User.objects.filter(is_superuser=True,is_active=True),required=False,initial=t.assigned)
    if request.method=='POST' and form.is_valid():
        if t.status=='closed' and request.user.platform_role!='admin': raise PermissionDenied
        SupportMessage.objects.create(ticket=t,sender=request.user,body=form.cleaned_data['body'])
        if request.user.platform_role=='admin':
            for f in ['status','priority','assigned']: setattr(t,f,form.cleaned_data[f])
            t.save();notify(t.user,'Support update',t.subject)
        audit(request.user,'ticket_reply',t.pk);return redirect('support-detail',pk=pk)
    return render(request,'layouts/thread.html',{'title':t.subject,'thread':t.replies.select_related('sender').all(),'form':form,'ticket':t})
