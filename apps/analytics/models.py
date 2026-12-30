from django.db import models
from django.conf import settings
from apps.shops.models import MedicalShop
class SearchLog(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    query=models.CharField(max_length=200)
    created=models.DateTimeField(auto_now_add=True)
class ShopViewLog(models.Model):
    shop=models.ForeignKey(MedicalShop,on_delete=models.CASCADE)
    action=models.CharField(max_length=20,choices=[('view','View'),('call','Call'),('direction','Directions'),('search','Search')])
    created=models.DateTimeField(auto_now_add=True)
class MedicineDemand(models.Model):
    shop=models.ForeignKey(MedicalShop,on_delete=models.CASCADE)
    medicine=models.ForeignKey('medicines.MedicineMaster',on_delete=models.CASCADE)
    day=models.DateField()
    count=models.PositiveIntegerField(default=0)
    class Meta: constraints=[models.UniqueConstraint(fields=['shop','medicine','day'],name='unique_daily_demand')]
