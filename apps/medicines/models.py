from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator,MaxValueValidator
from django.core.exceptions import ValidationError
from decimal import Decimal
from apps.shops.models import MedicalShop
class Category(models.Model):
    name=models.CharField(max_length=100,unique=True)
    def __str__(self): return self.name
class TherapeuticClass(models.Model):
    name=models.CharField(max_length=100,unique=True)
    def __str__(self): return self.name
class MedicineMaster(models.Model):
    name=models.CharField(max_length=160,db_index=True)
    brand=models.CharField(max_length=100,blank=True)
    generic=models.CharField(max_length=150,blank=True)
    composition=models.CharField(max_length=250,blank=True)
    strength=models.CharField(max_length=80,blank=True)
    formulation=models.CharField(max_length=80,blank=True)
    manufacturer=models.CharField(max_length=150)
    barcode=models.CharField(max_length=100,blank=True,db_index=True)
    category=models.ForeignKey(Category,null=True,blank=True,on_delete=models.PROTECT)
    therapeutic_class=models.ForeignKey(TherapeuticClass,null=True,blank=True,on_delete=models.PROTECT)
    description=models.TextField(blank=True)
    prescription_required=models.BooleanField(default=False)
    image=models.ImageField(upload_to='medicines/',blank=True)
    active=models.BooleanField(default=True)
    pack_size=models.CharField(max_length=120,blank=True)
    medicine_type=models.CharField(max_length=60,blank=True)
    reference_price=models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,validators=[MinValueValidator(Decimal('0.01'))])
    discontinued=models.BooleanField(default=False)
    source_key=models.CharField(max_length=64,null=True,blank=True,unique=True,editable=False)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['name','brand','strength','manufacturer','formulation','pack_size','composition'],condition=models.Q(source_key__isnull=True),name='unique_manual_medicine_identity'),models.CheckConstraint(condition=models.Q(discontinued=False)|models.Q(active=False),name='discontinued_medicine_inactive')]
    def __str__(self):
        return ' · '.join(s for s in (self.name,self.strength,self.manufacturer,self.pack_size) if s)

class MedicineSourceRecord(models.Model):
    # Original dataset IDs are not Medigo catalog primary keys.
    source_id=models.PositiveIntegerField(primary_key=True)
    medicine=models.ForeignKey(MedicineMaster,on_delete=models.PROTECT,related_name='source_records')
    data=models.JSONField()
    imported=models.DateTimeField(auto_now_add=True)
class ShopInventory(models.Model):
    shop=models.ForeignKey(MedicalShop,on_delete=models.CASCADE,related_name='inventory')
    medicine=models.ForeignKey(MedicineMaster,on_delete=models.PROTECT,related_name='listings')
    quantity=models.PositiveIntegerField(default=0)
    mrp=models.DecimalField(max_digits=10,decimal_places=2,validators=[MinValueValidator(Decimal('0.01'))])
    price=models.DecimalField(max_digits=10,decimal_places=2,validators=[MinValueValidator(Decimal('0.01'))])
    low_threshold=models.PositiveIntegerField(default=5)
    active=models.BooleanField(default=True)
    updated=models.DateTimeField(auto_now=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['shop','medicine'],name='unique_inventory_medicine'),models.CheckConstraint(condition=models.Q(price__lte=models.F('mrp'),price__gt=0,mrp__gt=0),name='valid_inventory_price')]
    def clean(self):
        if self.price is not None and self.mrp is not None and self.price>self.mrp: raise ValidationError({'price':'Selling price cannot exceed MRP.'})
    @property
    def discount(self): return round((self.mrp-self.price)/self.mrp*100,1) if self.mrp else 0
    @property
    def stock(self): return 'Out of stock' if not self.quantity else 'Low stock' if self.quantity<=self.low_threshold else 'In stock'
    def __str__(self): return str(self.medicine)
class ShopOffer(models.Model):
    shop=models.ForeignKey(MedicalShop,on_delete=models.CASCADE,related_name='offers')
    medicine=models.ForeignKey(MedicineMaster,null=True,blank=True,on_delete=models.PROTECT)
    title=models.CharField(max_length=150)
    discount=models.DecimalField(max_digits=5,decimal_places=2,validators=[MinValueValidator(0),MaxValueValidator(100)])
    starts=models.DateField()
    ends=models.DateField()
    terms=models.TextField()
    active=models.BooleanField(default=True)
    def clean(self):
        if self.starts and self.ends and self.ends<self.starts: raise ValidationError({'ends':'End date must follow start date.'})
    def __str__(self): return self.title
class CatalogRequest(models.Model):
    shop=models.ForeignKey(MedicalShop,on_delete=models.CASCADE)
    name=models.CharField(max_length=150)
    strength=models.CharField(max_length=80)
    manufacturer=models.CharField(max_length=150)
    notes=models.TextField(blank=True)
    status=models.CharField(max_length=15,choices=[(x,x.title()) for x in ('pending','approved','rejected')],default='pending')
    reason=models.TextField(blank=True)
    created=models.DateTimeField(auto_now_add=True)
    def __str__(self): return f'{self.name} {self.strength}'
class ImportBatch(models.Model):
    shop=models.ForeignKey(MedicalShop,on_delete=models.CASCADE)
    filename=models.CharField(max_length=200)
    rows=models.JSONField(default=list)
    errors=models.JSONField(default=list)
    status=models.CharField(max_length=15,default='preview')
    created=models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.filename
