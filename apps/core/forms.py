from django import forms
from django.forms import modelform_factory
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.contrib.auth import password_validation
from apps.shops.models import MedicalShop,LicenseDocument
from apps.accounts.models import User
from pathlib import Path
class MobileForm(forms.Form):
    mobile=forms.CharField(max_length=10,validators=[RegexValidator(r'^[6-9][0-9]{9}$','Enter a valid 10-digit Indian mobile number.')])
class OTPForm(forms.Form):
    code=forms.CharField(min_length=6,max_length=6,validators=[RegexValidator(r'^\d{6}$')])
class LocationForm(forms.Form):
    city=forms.CharField(required=False,max_length=100)
    pin=forms.CharField(required=False,max_length=6,validators=[RegexValidator(r'^\d{6}$')])
    latitude=forms.FloatField(required=False,min_value=-90,max_value=90,widget=forms.HiddenInput)
    longitude=forms.FloatField(required=False,min_value=-180,max_value=180,widget=forms.HiddenInput)
    radius=forms.IntegerField(min_value=1,max_value=20,initial=10)
    def clean(self):
        d=super().clean()
        if (d.get('latitude') is None)!=(d.get('longitude') is None): raise ValidationError('Both coordinates are required.')
        if not d.get('city') and not d.get('pin') and d.get('latitude') is None: raise ValidationError('Provide location or city/PIN.')
        return d
class ProfileForm(forms.ModelForm):
    class Meta:
        model=User; fields=['first_name','last_name','email','notification_email']
class ShopForm(forms.ModelForm):
    class Meta:
        model=MedicalShop
        exclude=['owner','parent','status','reason','created','override']
        widgets={'license_valid_until':forms.DateInput(attrs={'type':'date'},format='%Y-%m-%d')}
    def clean(self):
        d=super().clean()
        if (d.get('latitude') is None)!=(d.get('longitude') is None): raise ValidationError('Enter both coordinates or neither.')
        return d
class DocumentForm(forms.ModelForm):
    class Meta: model=LicenseDocument; fields=['label','document']
    def clean_document(self):
        f=self.cleaned_data['document']
        if f.size>5*1024*1024: raise ValidationError('Maximum 5 MB.')
        head=f.read(12); f.seek(0)
        if not (Path(f.name).suffix.lower()=='.pdf' and head.startswith(b'%PDF-') or Path(f.name).suffix.lower() in ['.jpg','.jpeg'] and head.startswith(b'\xff\xd8\xff') or Path(f.name).suffix.lower()=='.png' and head.startswith(b'\x89PNG\r\n\x1a\n')): raise ValidationError('Choose a PDF, JPEG or PNG.')
        return f
class StaffForm(forms.Form):
    username=forms.CharField(max_length=150)
    email=forms.EmailField()
    password=forms.CharField(widget=forms.PasswordInput)
    inventory=forms.BooleanField(required=False,initial=True)
    offers=forms.BooleanField(required=False)
    reviews=forms.BooleanField(required=False)
    def clean_username(self):
        v=self.cleaned_data['username']
        if User.objects.filter(username=v).exists(): raise ValidationError('Username already used.')
        return v
    def clean_password(self):
        p=self.cleaned_data['password']; password_validation.validate_password(p); return p
def model_form(model,fields):
    widgets={}
    for f in fields:
        field=model._meta.get_field(f)
        if field.get_internal_type()=='DateField': widgets[f]=forms.DateInput(attrs={'type':'date'},format='%Y-%m-%d')
        if field.get_internal_type()=='TimeField': widgets[f]=forms.TimeInput(attrs={'type':'time'},format='%H:%M')
    return modelform_factory(model,fields=fields,widgets=widgets)
