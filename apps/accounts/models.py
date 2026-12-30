from django.contrib.auth.models import AbstractUser
from django.db import models
class User(AbstractUser):
    ROLE=[('admin','Super Admin'),('partner','Pharmacy Partner'),('customer','Customer')]
    role=models.CharField(max_length=12,choices=ROLE,default='customer')
    mobile=models.CharField(max_length=15,unique=True,null=True,blank=True)
    verified=models.BooleanField(default=False)
    city=models.CharField(max_length=100,blank=True)
    pin=models.CharField(max_length=6,blank=True)
    latitude=models.FloatField(null=True,blank=True)
    longitude=models.FloatField(null=True,blank=True)
    radius=models.PositiveSmallIntegerField(default=10)
    notification_email=models.BooleanField(default=True)
    @property
    def platform_role(self):
        return 'admin' if self.is_superuser else self.role
class OTPChallenge(models.Model):
    mobile=models.CharField(max_length=15,db_index=True)
    role=models.CharField(max_length=12)
    digest=models.CharField(max_length=255)
    created=models.DateTimeField(auto_now_add=True)
    attempts=models.PositiveSmallIntegerField(default=0)
    consumed=models.BooleanField(default=False)
