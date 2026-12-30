from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator,MaxValueValidator,RegexValidator
from django.core.files.storage import FileSystemStorage
from django.utils import timezone
from datetime import timedelta
def private_storage(): return FileSystemStorage(location=settings.PRIVATE_ROOT,base_url='/protected/')
class MedicalShop(models.Model):
    STATUS=[(x,x.title()) for x in ('pending','approved','rejected','suspended')]
    owner=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='shops')
    parent=models.ForeignKey('self',null=True,blank=True,on_delete=models.PROTECT,related_name='branches')
    name=models.CharField(max_length=160)
    owner_name=models.CharField(max_length=150)
    phone=models.CharField(max_length=15)
    email=models.EmailField()
    address=models.TextField()
    city=models.CharField(max_length=100,db_index=True)
    district=models.CharField(max_length=100)
    state=models.CharField(max_length=100)
    pin=models.CharField(max_length=6,validators=[RegexValidator(r'^\d{6}$')])
    latitude=models.FloatField(null=True,blank=True,validators=[MinValueValidator(-90),MaxValueValidator(90)])
    longitude=models.FloatField(null=True,blank=True,validators=[MinValueValidator(-180),MaxValueValidator(180)])
    radius=models.PositiveSmallIntegerField(default=20,validators=[MinValueValidator(1),MaxValueValidator(20)])
    registration_number=models.CharField(max_length=100)
    license_number=models.CharField(max_length=100,unique=True)
    license_valid_until=models.DateField()
    pharmacist=models.CharField(max_length=150)
    gst=models.CharField(max_length=30,blank=True)
    whatsapp=models.CharField(max_length=15,blank=True)
    photo=models.ImageField(upload_to='shops/',blank=True)
    status=models.CharField(max_length=12,choices=STATUS,default='pending',db_index=True)
    reason=models.TextField(blank=True)
    override=models.CharField(max_length=10,choices=[('auto','Use weekly hours'),('open','Open'),('closed','Closed')],default='auto')
    created=models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.name
    @property
    def open_status(self):
        if self.override!='auto': return self.override.title()
        now=timezone.localtime(); day=now.weekday(); t=now.time()
        for h in self.hours.filter(day__in=[day,(day-1)%7],closed=False):
            if h.day==day and (h.opens<=t<h.closes if h.opens<h.closes else t>=h.opens): return 'Open'
            if h.day==(day-1)%7 and h.opens>h.closes and t<h.closes: return 'Open'
        return 'Closed' if self.hours.exists() else 'Hours not provided'
class LicenseDocument(models.Model):
    shop=models.ForeignKey(MedicalShop,on_delete=models.CASCADE,related_name='documents')
    document=models.FileField(storage=private_storage,upload_to='licenses/')
    label=models.CharField(max_length=100)
    created=models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.label
class VerificationHistory(models.Model):
    shop=models.ForeignKey(MedicalShop,on_delete=models.CASCADE,related_name='verification_history')
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,null=True,on_delete=models.SET_NULL)
    status=models.CharField(max_length=20)
    reason=models.TextField()
    created=models.DateTimeField(auto_now_add=True)
class ShopHours(models.Model):
    shop=models.ForeignKey(MedicalShop,on_delete=models.CASCADE,related_name='hours')
    day=models.PositiveSmallIntegerField(choices=list(enumerate(['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'])))
    opens=models.TimeField()
    closes=models.TimeField()
    closed=models.BooleanField(default=False)
    class Meta: constraints=[models.UniqueConstraint(fields=['shop','day'],name='unique_shop_day')]
class ShopStaff(models.Model):
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='staff_membership')
    shop=models.ForeignKey(MedicalShop,on_delete=models.CASCADE,related_name='staff')
    inventory=models.BooleanField(default=True)
    offers=models.BooleanField(default=False)
    reviews=models.BooleanField(default=False)
    active=models.BooleanField(default=True)
    def __str__(self): return self.user.username
class IntegrationKey(models.Model):
    shop=models.ForeignKey(MedicalShop,on_delete=models.CASCADE)
    label=models.CharField(max_length=100)
    digest=models.CharField(max_length=64,unique=True,editable=False)
    prefix=models.CharField(max_length=16)
    active=models.BooleanField(default=True)
    created=models.DateTimeField(auto_now_add=True)
