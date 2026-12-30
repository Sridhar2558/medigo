import json,hmac,hashlib,io
from django.conf import settings
from django.shortcuts import render,redirect,get_object_or_404
from django.http import HttpResponse,FileResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.db import transaction
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.urls import reverse
from apps.core.services import *
from apps.core.ui import *
from apps.shops.partner_views import shop_or_redirect
from apps.subscriptions.models import *
from apps.payments.models import *
import razorpay
from reportlab.pdfgen import canvas
@role('partner')
def subscription(request):
    shop,r=shop_or_redirect(request,owner=True)
    if r:return r
    base=account_shop(shop)
    s=ShopSubscription.objects.filter(shop=base).first()
    return render(request,'partner/subscription_detail.html',{'title':'Subscription center','shop':base,'subscription':s,'plans':SubscriptionPlan.objects.filter(active=True).exclude(code='trial').order_by('price')})
@role('partner')
def checkout(request,pk):
    shop,r=shop_or_redirect(request,owner=True)
    if r:return r
    shop=account_shop(shop)
    p=get_object_or_404(SubscriptionPlan,pk=pk,active=True)
    if p.code in ('trial','enterprise') or p.price<=0: raise PermissionDenied
    if shop.status!='approved':
        return render(request,'partner/feature_locked.html',{'title':'Pharmacy approval required','description':'Your pharmacy must be verified before purchasing a subscription.'},status=403)
    configured=bool(settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET and settings.RAZORPAY_WEBHOOK_SECRET)
    if request.method=='POST' and configured:
        client=razorpay.Client(auth=(settings.RAZORPAY_KEY_ID,settings.RAZORPAY_KEY_SECRET))
        try: order=client.order.create({'amount':int(p.price*100),'currency':'INR','notes':{'shop_id':str(shop.pk),'plan_id':str(p.pk)}})
        except Exception: messages.error(request,'Payment provider unavailable. No subscription activated.')
        else:
            t=PaymentTransaction.objects.create(shop=shop,plan=p,plan_name=p.name,amount=int(p.price*100),duration=p.duration,terms=terms(p),order_id=order['id'])
            audit(request.user,'payment_order_created',t.pk)
            return redirect('partner-payment',pk=t.pk)
    return render(request,'partner/checkout.html',{'title':'Review subscription','plan':p,'configured':configured})
@role('partner','admin')
def payment(request,pk):
    qs=PaymentTransaction.objects.all() if request.user.platform_role=='admin' else PaymentTransaction.objects.filter(shop__owner=request.user)
    t=get_object_or_404(qs,pk=pk)
    return render(request,'partner/payment_detail.html',{'title':'Subscription payment','payment':t,'key':settings.RAZORPAY_KEY_ID,'customer':request.user.platform_role=='partner','events':t.paymentevent_set.all()})
@role('partner')
def history(request):
    if hasattr(request.user,'staff_membership'): raise PermissionDenied
    return table(request,'Payments and receipts',['Plan','Amount (₹)','Status','Date'],[([t.plan_name,t.rupees,t.status,t.created],[link('View','partner-payment',t.pk)]+([link('Receipt','receipt',t.pk)] if t.status=='paid' else [])) for t in PaymentTransaction.objects.filter(shop__owner=request.user).order_by('-created')])
@role('admin','partner')
def receipt(request,pk):
    qs=PaymentTransaction.objects.all() if request.user.platform_role=='admin' else PaymentTransaction.objects.filter(shop__owner=request.user)
    t=get_object_or_404(qs,pk=pk,status='paid')
    out=io.BytesIO();c=canvas.Canvas(out);c.setFont('Helvetica-Bold',22);c.drawString(50,790,'Medigo | Subscription receipt')
    c.setFont('Helvetica',12)
    for i,line in enumerate([f'Receipt #{t.pk}',f'Pharmacy: {t.shop.name}',f'Plan: {t.plan_name}',f'Amount: INR {t.rupees}',f'Gateway payment: {t.payment_id}',f'Created: {t.created.date()}','This is a subscription receipt, not a medicine purchase.']): c.drawString(50,750-i*25,line)
    c.save();out.seek(0);audit(request.user,'receipt_downloaded',t.pk)
    return FileResponse(out,as_attachment=True,filename=f'medigo_receipt_{t.pk}.pdf')
@csrf_exempt
@require_POST
def webhook(request):
    secret=settings.RAZORPAY_WEBHOOK_SECRET
    sig=request.headers.get('X-Razorpay-Signature','')
    if not secret or not hmac.compare_digest(hmac.new(secret.encode(),request.body,hashlib.sha256).hexdigest(),sig): return HttpResponse(status=400)
    try:
        data=json.loads(request.body);kind=data['event'];p=data['payload']['payment']['entity'];order=p['order_id'];pid=p['id']
        event=request.headers.get('X-Razorpay-Event-Id') or hashlib.sha256(request.body).hexdigest()
    except (KeyError,TypeError,ValueError): return HttpResponse(status=400)
    with transaction.atomic():
        t=PaymentTransaction.objects.select_for_update().filter(order_id=order).first()
        if not t or p.get('amount')!=t.amount or p.get('currency')!=t.currency: return HttpResponse(status=400)
        if PaymentEvent.objects.filter(event_id=event).exists(): return HttpResponse(status=200)
        if kind=='payment.captured' and p.get('status')=='captured':
            if t.status=='paid':
                if t.payment_id!=pid:return HttpResponse(status=400)
            else:
                if PaymentTransaction.objects.filter(payment_id=pid).exclude(pk=t.pk).exists(): return HttpResponse(status=400)
                t.status='paid';t.payment_id=pid;t.save(update_fields=['status','payment_id'])
                activate(t.shop,t.plan,'Verified payment '+t.order_id,duration=t.duration,snapshot=t.terms,extend=True)
                audit(None,'payment_verified',t.pk);notify(t.shop.owner,'Subscription activated',t.plan_name)
        elif kind=='payment.failed' and t.status!='paid':
            t.status='failed';t.save(update_fields=['status']);audit(None,'payment_failed',t.pk)
        PaymentEvent.objects.create(event_id=event,transaction=t,event=kind)
    return HttpResponse(status=200)
