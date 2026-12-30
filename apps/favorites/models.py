from django.db import models
from django.conf import settings
from apps.shops.models import MedicalShop
from apps.medicines.models import MedicineMaster
class FavoriteShop(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    shop=models.ForeignKey(MedicalShop,on_delete=models.CASCADE)
    class Meta: constraints=[models.UniqueConstraint(fields=['user','shop'],name='unique_saved_shop')]
class FavoriteMedicine(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    medicine=models.ForeignKey(MedicineMaster,on_delete=models.CASCADE)
    class Meta: constraints=[models.UniqueConstraint(fields=['user','medicine'],name='unique_saved_medicine')]
