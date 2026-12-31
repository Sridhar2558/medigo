from django.db import models
from apps.subscriptions.models import SubscriptionPlan
from apps.shops.models import MedicalShop
class PaymentTransaction(models.Model):
    shop=models.ForeignKey(MedicalShop,on_delete=models.PROTECT)
    plan=models.ForeignKey(SubscriptionPlan,on_delete=models.PROTECT)
    plan_name=models.CharField(max_length=100)
    amount=models.PositiveIntegerField()
    duration=models.PositiveIntegerField()
    terms=models.JSONField(default=dict)
    currency=models.CharField(max_length=3,default='INR')
    order_id=models.CharField(max_length=150,unique=True)
    payment_id=models.CharField(max_length=150,unique=True,null=True,blank=True)
    status=models.CharField(max_length=20,default='pending')
    gateway_mode=models.CharField(max_length=8,default='unknown',choices=[('test','Test'),('live','Live'),('unknown','Legacy / unknown')])
    paid_at=models.DateTimeField(null=True,blank=True)
    created=models.DateTimeField(auto_now_add=True)
    @property
    def rupees(self): return f'{self.amount/100:.2f}'
    def __str__(self): return self.order_id
class PaymentEvent(models.Model):
    event_id=models.CharField(max_length=200,unique=True)
    transaction=models.ForeignKey(PaymentTransaction,on_delete=models.PROTECT)
    event=models.CharField(max_length=60)
    created=models.DateTimeField(auto_now_add=True)
