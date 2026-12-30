from django.shortcuts import render,redirect
from django.contrib import messages
from django.core.paginator import Paginator
from django.urls import reverse
from django.db import transaction,IntegrityError
from django.core.exceptions import ValidationError
from apps.core.services import audit
from apps.core.forms import model_form
from django.db.models import Q
def link(label,name,*args): return (label,reverse(name,args=args))
def table(request,title,headers,rows,actions=(),description='',search=True,template='layouts/table.html'):
    # rows: list of (cells, list of (label,url))
    q=request.GET.get('q','').strip().casefold()
    if q and search: rows=[r for r in rows if q in ' '.join(str(c) for c in r[0]).casefold()]
    page=Paginator(rows,20).get_page(request.GET.get('page'))
    return render(request,template,dict(title=title,headers=headers,page=page,actions=actions,description=description,search=search,q=request.GET.get('q','')))
def form_page(request,title,form,save,back,description='',template='layouts/form.html'):
    if request.method=='POST' and form.is_valid():
        try:
            with transaction.atomic(): save(form)
        except (ValidationError,IntegrityError) as exc:
            form.add_error(None,'; '.join(exc.messages) if isinstance(exc,ValidationError) else 'This record conflicts with existing data.')
        else:
            messages.success(request,'Changes saved successfully.'); return redirect(back)
    return render(request,template,dict(title=title,form=form,description=description,back=back))
def crud_form(request,title,model,fields,back,instance=None,prepare=None,description=''):
    form=model_form(model,fields)(request.POST or None,request.FILES or None,instance=instance)
    def save(f):
        obj=f.save(commit=False)
        if prepare: prepare(obj)
        obj.full_clean(); obj.save()
        safe_fields={'active','visible','is_active','price','mrp','quantity','rating','status','duration','products','staff','branches','offers','discount','analytics','bulk_import','demand','api_access','published','override'}
        changes={k:str(f.cleaned_data[k]) for k in f.changed_data if k in safe_fields and k in f.cleaned_data}
        before={k:str(f.initial.get(k)) for k in changes} if instance else {}
        audit(request.user,'update' if instance else 'create',f'{model.__name__}:{obj.pk}',before=before,after=changes)
    return form_page(request,title,form,save,back,description)
def confirm(request,title,description,save,back):
    from django import forms
    return form_page(request,title,forms.Form(request.POST if request.method=='POST' else None),lambda f:save(),back,description,'layouts/confirm.html')
