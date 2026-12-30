from django.db import models
from django.conf import settings
class AuditLog(models.Model):
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,null=True,on_delete=models.SET_NULL)
    role=models.CharField(max_length=20)
    action=models.CharField(max_length=100,db_index=True)
    target=models.CharField(max_length=200)
    detail=models.JSONField(default=dict)
    created=models.DateTimeField(auto_now_add=True,db_index=True)
class ContentPage(models.Model):
    slug=models.SlugField(unique=True)
    title=models.CharField(max_length=200)
    body=models.TextField()
    published=models.BooleanField(default=False)
    def __str__(self): return self.title
class Banner(models.Model):
    title=models.CharField(max_length=120)
    body=models.TextField()
    starts=models.DateField()
    ends=models.DateField()
    active=models.BooleanField(default=True)
    def __str__(self): return self.title
class SupportTicket(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    subject=models.CharField(max_length=200)
    status=models.CharField(max_length=20,choices=[(x,x.title()) for x in ('open','in_progress','closed')],default='open')
    priority=models.CharField(max_length=15,choices=[(x,x.title()) for x in ('normal','high','urgent')],default='normal')
    assigned=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,blank=True,related_name='assigned_tickets')
    created=models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.subject
class SupportMessage(models.Model):
    ticket=models.ForeignKey(SupportTicket,on_delete=models.CASCADE,related_name='replies')
    sender=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    body=models.TextField()
    created=models.DateTimeField(auto_now_add=True)
class ManagerAssignment(models.Model):
    shop=models.OneToOneField('shops.MedicalShop',on_delete=models.CASCADE)
    manager=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='managed_pharmacies')
    updated=models.DateTimeField(auto_now=True)
