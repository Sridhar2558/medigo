from django.db import models
from django.conf import settings
class Notification(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    title=models.CharField(max_length=200)
    body=models.TextField()
    read=models.BooleanField(default=False)
    dedupe=models.CharField(max_length=180,null=True,blank=True,unique=True)
    created=models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.title
class NotificationBroadcast(models.Model):
    title=models.CharField(max_length=200)
    body=models.TextField()
    audience=models.CharField(max_length=15,choices=[('all','Everyone'),('customer','Customers'),('partner','Partners')])
    created=models.DateTimeField(auto_now_add=True)
    sent_count=models.PositiveIntegerField(default=0)
