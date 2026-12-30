from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator,MaxValueValidator
from apps.shops.models import MedicalShop
from apps.medicines.models import MedicineMaster
class Review(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    shop=models.ForeignKey(MedicalShop,on_delete=models.CASCADE,related_name='reviews')
    rating=models.PositiveSmallIntegerField(validators=[MinValueValidator(1),MaxValueValidator(5)])
    comment=models.TextField()
    reply=models.TextField(blank=True)
    visible=models.BooleanField(default=True)
    updated=models.DateTimeField(auto_now=True)
    class Meta: constraints=[models.UniqueConstraint(fields=['user','shop'],name='unique_review')]
    def __str__(self): return f'{self.shop} · {self.rating}/5'
class ReportIncorrectData(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    shop=models.ForeignKey(MedicalShop,null=True,blank=True,on_delete=models.SET_NULL)
    medicine=models.ForeignKey(MedicineMaster,null=True,blank=True,on_delete=models.SET_NULL)
    review=models.ForeignKey(Review,null=True,blank=True,on_delete=models.SET_NULL)
    kind=models.CharField(max_length=20,choices=[(x,x.title()) for x in ('stock','price','review','other')])
    comment=models.TextField()
    status=models.CharField(max_length=15,choices=[(x,x.title()) for x in ('open','resolved','dismissed')],default='open')
    resolution=models.TextField(blank=True)
    created=models.DateTimeField(auto_now_add=True)
    def __str__(self): return f'{self.get_kind_display()} report #{self.pk}'
