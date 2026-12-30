import secrets,requests
from datetime import timedelta
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate,login,logout
from django.contrib.auth.hashers import make_password,check_password
from django.core.exceptions import PermissionDenied
from django.shortcuts import render,redirect
from django.utils import timezone
from django.db import transaction
from django.views.decorators.http import require_POST
from apps.accounts.models import User,OTPChallenge
from apps.core.forms import MobileForm,OTPForm,ProfileForm,LocationForm
from apps.core.services import audit,role
class Credentials(forms.Form):
    username=forms.CharField()
    password=forms.CharField(widget=forms.PasswordInput)
def login_page(request,role):
    if role not in ('admin','partner','customer'): raise PermissionDenied
    if request.user.is_authenticated: return redirect('dashboard')
    form=(Credentials if role=='admin' or (role=='partner' and request.GET.get('staff')) else MobileForm)(request.POST or None)
    if request.method=='POST' and form.is_valid():
        if isinstance(form,Credentials):
            user=authenticate(request,**form.cleaned_data)
            if user and user.platform_role==role and (role=='admin' or hasattr(user,'staff_membership')):
                login(request,user); audit(user,'login'); return redirect('dashboard')
            form.add_error(None,'Invalid credentials or role.')
        else:
            mobile=form.cleaned_data['mobile']
            last=OTPChallenge.objects.filter(mobile=mobile).order_by('-created').first()
            if last and last.created>timezone.now()-timedelta(seconds=60): form.add_error(None,'Please wait 60 seconds before requesting another code.')
            elif OTPChallenge.objects.filter(mobile=mobile,created__gte=timezone.now()-timedelta(hours=1)).count()>=5: form.add_error(None,'Too many requests. Try again in an hour.')
            else:
                code=f'{secrets.randbelow(1000000):06d}'
                if settings.DEBUG and not settings.SMS_WEBHOOK_URL: print(f'Medigo development OTP for {mobile}: {code}',flush=True)
                elif settings.SMS_WEBHOOK_URL:
                    try: requests.post(settings.SMS_WEBHOOK_URL,json={'mobile':mobile,'code':code},headers={'Authorization':'Bearer '+settings.SMS_WEBHOOK_TOKEN},timeout=10).raise_for_status()
                    except requests.RequestException: form.add_error(None,'SMS service unavailable. Try again later.'); return render(request,'auth/login.html',{'form':form,'login_role':role})
                else: form.add_error(None,'SMS delivery is not configured.'); return render(request,'auth/login.html',{'form':form,'login_role':role})
                OTPChallenge.objects.filter(mobile=mobile,consumed=False).update(consumed=True)
                ch=OTPChallenge.objects.create(mobile=mobile,role=role,digest=make_password(code))
                request.session['otp']=ch.pk; audit(None,'otp_sent',role); return redirect('otp')
    return render(request,'auth/login.html',{'form':form,'login_role':role})
@transaction.atomic
def otp(request):
    ch=OTPChallenge.objects.select_for_update().filter(pk=request.session.get('otp'),consumed=False).first()
    if not ch: return redirect('login',role='customer')
    form=OTPForm(request.POST or None)
    if request.method=='POST' and form.is_valid():
        if ch.attempts>=5 or ch.created<timezone.now()-timedelta(minutes=5): form.add_error(None,'Code expired or attempts exhausted. Request a new code.')
        else:
            ch.attempts+=1; ch.save(update_fields=['attempts'])
            if not check_password(form.cleaned_data['code'],ch.digest): form.add_error('code','Incorrect code.'); audit(None,'otp_failed',ch.role)
            else:
                ch.consumed=True; ch.save(update_fields=['consumed'])
                user=User.objects.filter(mobile=ch.mobile).first()
                if user and (user.platform_role!=ch.role or not user.is_active): form.add_error(None,'Account unavailable for this role.')
                else:
                    if not user:
                        user=User(username=f'{ch.role}_{ch.mobile}',role=ch.role,mobile=ch.mobile,verified=True); user.set_unusable_password(); user.save(); audit(user,'registration')
                    user.verified=True; user.save(update_fields=['verified'])
                    login(request,user,backend='django.contrib.auth.backends.ModelBackend'); audit(user,'otp_verified'); audit(user,'login')
                    request.session.pop('otp',None)
                    if ch.role=='customer' and not user.first_name: return redirect('profile')
                    return redirect('dashboard')
    return render(request,'auth/otp.html',{'form':form,'login_role':ch.role})
@require_POST
def logout_page(request):
    if request.user.is_authenticated: audit(request.user,'logout')
    logout(request); return redirect('home')
@role('customer','partner','admin')
def profile(request):
    form=ProfileForm(request.POST or None,instance=request.user)
    if request.method=='POST' and form.is_valid():
        form.save(); audit(request.user,'profile_updated'); messages.success(request,'Profile saved.')
        if request.user.platform_role=='customer' and not request.user.city and request.user.latitude is None: return redirect('customer-location')
        return redirect('dashboard')
    return render(request,'layouts/form.html',{'title':'Your profile','form':form})
@role('customer')
def location(request):
    form=LocationForm(request.POST or None,initial={k:getattr(request.user,k) for k in ['city','pin','latitude','longitude','radius']})
    if request.method=='POST' and form.is_valid():
        for k,v in form.cleaned_data.items(): setattr(request.user,k,v)
        request.user.save(update_fields=list(form.cleaned_data)); audit(request.user,'location_updated'); messages.success(request,'Location saved.'); return redirect('dashboard')
    return render(request,'customer/location.html',{'form':form,'title':'Find pharmacies near you'})
