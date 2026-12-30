import os,sys
sys.path.insert(0,os.getcwd())
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from django.test import Client
from apps.accounts.models import User
from apps.core.context import NAV
from django.urls import reverse
from playwright.sync_api import sync_playwright
from django.conf import settings
if not settings.DEBUG: raise RuntimeError('Run this smoke test in a disposable development database only.')
admin,created=User.objects.get_or_create(username='test_browser_admin',defaults={'is_superuser':True,'is_staff':True,'role':'admin'})
u=[('customer',User.objects.get(username='fictional_customer')),('partner',User.objects.get(username='fictional_partner')),('admin',admin)]
sessions=[]
for role,user in u:
 client=Client();client.force_login(user);sessions.append((role,client.cookies['sessionid'].value))
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or None,headless=True,args=['--no-sandbox'])
 errors=[];count=0
 for role,cookie in sessions:
    for viewport in [{'width':1440,'height':900},{'width':390,'height':844},{'width':768,'height':1024}]:
        ctx=b.new_context(viewport=viewport)
        ctx.add_cookies([{'name':'sessionid','value':cookie,'url':'http://127.0.0.1:8000'}])
        page=ctx.new_page()
        page.on('pageerror',lambda e:errors.append(str(e)))
        for label,name in NAV[role]:
            url='http://127.0.0.1:8000'+reverse(name)
            res=page.goto(url,wait_until='domcontentloaded')
            if res.status!=200: errors.append(f'{role} {url} HTTP {res.status}')
            if page.evaluate('document.documentElement.scrollWidth > window.innerWidth+1'): errors.append(f'{role} {url} overflow {viewport}')
            count+=1
        page.goto('http://127.0.0.1:8000/dashboard/')
        page.screenshot(path=f'smoke-{role}-{viewport["width"]}.png')
        ctx.close()
 page=b.new_page(viewport={'width':1440,'height':900});page.goto('http://127.0.0.1:8000/');page.screenshot(path='smoke-home.png')
 b.close()
 print(f'Checked {count} role/navigation screens at three viewports. Errors: {errors}')
 if errors:sys.exit(1)
