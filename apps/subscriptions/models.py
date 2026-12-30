from django.db import models
from django.utils import timezone
from django.core.validators import MinValueValidator
from apps.shops.models import MedicalShop
class SubscriptionPlan(models.Model):
    code=models.SlugField(unique=True)
    name=models.CharField(max_length=80)
    description=models.TextField(blank=True)
    price=models.DecimalField(max_digits=10,decimal_places=2,validators=[MinValueValidator(0)])
    duration=models.PositiveIntegerField(default=30,validators=[MinValueValidator(1)])
    products=models.PositiveIntegerField(null=True,blank=True,help_text='Blank = unlimited')
    staff=models.PositiveIntegerField(null=True,blank=True)
    branches=models.PositiveIntegerField(null=True,blank=True,default=1)
    offers=models.PositiveIntegerField(null=True,blank=True,default=0)
    analytics=models.BooleanField(default=False)
    bulk_import=models.BooleanField(default=False)
    demand=models.BooleanField(default=False)
    api_access=models.BooleanField(default=False)
    active=models.BooleanField(default=True)
    def __str__(self): return self.name
class ShopSubscription(models.Model):
    shop=models.OneToOneField(MedicalShop,on_delete=models.PROTECT,related_name='subscription')
    plan=models.ForeignKey(SubscriptionPlan,on_delete=models.PROTECT)
    started=models.DateTimeField(default=timezone.now)
    ends=models.DateTimeField()
    trial_used=models.BooleanField(default=False)
    cancelled=models.BooleanField(default=False)
    terms=models.JSONField(default=dict)
    @property
    def eligible(self):
        from datetime import timedelta
        return not self.cancelled and timezone.now()<self.ends+timedelta(days=0 if self.plan.code=='trial' else 3)
    @property
    def days_left(self): return max(0,(self.ends-timezone.now()).days+1)
    def __str__(self): return f'{self.shop} · {self.plan}'
class SubscriptionHistory(models.Model):
    subscription=models.ForeignKey(ShopSubscription,on_delete=models.PROTECT)
    plan_name=models.CharField(max_length=100)
    reason=models.TextField()
    ends=models.DateTimeField()
    created=models.DateTimeField(auto_now_add=True)
