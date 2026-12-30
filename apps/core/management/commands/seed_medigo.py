from django.core.management.base import BaseCommand
from apps.subscriptions.models import SubscriptionPlan
from apps.core.models import ContentPage
from apps.accounts.models import User
from apps.shops.models import MedicalShop,ShopHours
from apps.medicines.models import Category,MedicineMaster,ShopInventory,ShopOffer
from apps.core.services import activate
from django.conf import settings
from django.utils import timezone
from datetime import timedelta,time
from decimal import Decimal
class Command(BaseCommand):
    help='Seed initial plans and public content. Optional fictional local demo records.'
    def add_arguments(self,p):p.add_argument('--demo',action='store_true')
    def handle(self,*a,**o):
        records=[
            ('trial','Free trial',0,14,50,0,1,0,False,False,False,False,'Basic listing and standard support. One initial approval trial.'),
            ('basic','Basic',499,30,500,0,1,1,False,False,False,False,'Basic listing, one offer banner and email support.'),
            ('standard','Standard',999,30,None,2,1,5,True,False,False,False,'Unlimited products, analytics and two staff seats.'),
            ('premium','Premium',1999,30,None,5,1,20,True,True,True,False,'Standard plus bulk import, demand insights and five staff seats.'),
            ('enterprise','Enterprise',0,30,None,None,None,None,True,True,True,True,'Custom commercial terms, multi-branch and unlimited staff. Contact support.')]
        keys=['name','price','duration','products','staff','branches','offers','analytics','bulk_import','demand','api_access','description']
        for code,*values in records: SubscriptionPlan.objects.get_or_create(code=code,defaults=dict(zip(keys,values)))
        pages={
        'about':('About Medigo','Medigo connects customers and participating pharmacies to help discover reported medicine availability. We are not an online medicine seller.'),
        'how-it-works':('How it works','Sign in with your mobile number. Set your location or enter city/PIN. Search medicines by exact identity, compare available listings, and contact the pharmacy before visiting. Pharmacies register, submit license documentation, and maintain their reported stock.'),
        'faq':('Frequently asked questions','Can I order medicines here? No.\nAre listed prices guaranteed? No. Confirm prices and availability directly with the medical shop.\nHow can a pharmacy join? Use the pharmacy partner sign-in, submit profile and license details, then wait for verification.'),
        'privacy':('Privacy information','Medigo stores account information, selected location, search history, and activity needed for discovery. GPS permission is optional. Contact details for verified pharmacies may be visible. License documents are restricted. Review this draft policy with your organization before production use.'),
        'terms':('Terms of use','Medigo is a discovery service; medicines are not sold or delivered here. Users should confirm availability and follow applicable prescription requirements. Partners must publish accurate listings and maintain valid licenses. This draft requires legal review before launch.'),
        'contact':('Contact and support','Sign in and select Support to submit a ticket. Pharmacy partners can use the same support center for subscription or verification questions.')}
        for slug,(title,body) in pages.items():ContentPage.objects.get_or_create(slug=slug,defaults=dict(title=title,body=body,published=True))
        if o['demo']:
            if not settings.DEBUG: self.stderr.write('Demo seeding is disabled outside development.');return
            u,_=User.objects.get_or_create(username='fictional_partner',defaults=dict(role='partner',mobile='9999999998',first_name='Demo Pharmacy',verified=True))
            c,_=User.objects.get_or_create(username='fictional_customer',defaults=dict(role='customer',mobile='9999999997',first_name='Demo Customer',verified=True,city='Demo City',pin='000000'))
            for user in (u,c):
                if user.has_usable_password():user.set_unusable_password();user.save(update_fields=['password'])
            shop,created=MedicalShop.objects.get_or_create(license_number='FICTIONAL-LIC-001',defaults=dict(owner=u,name='Demo Pharmacy (fictional)',owner_name='Demo Owner',phone='0000000000',email='demo@example.invalid',address='Example Street',city='Demo City',district='Demo District',state='Demo State',pin='000000',registration_number='DEMO-REG-001',license_valid_until=timezone.localdate()+timedelta(days=365),pharmacist='Fictional Pharmacist',status='approved'))
            if not ShopSubscriptionExists(shop):activate(shop,SubscriptionPlan.objects.get(code='premium'),'Fictional demo only')
            for day in range(7):ShopHours.objects.get_or_create(shop=shop,day=day,defaults={'opens':time(9),'closes':time(21)})
            category,_=Category.objects.get_or_create(name='Fictional demo category')
            for k in range(1,5):
                m,_=MedicineMaster.objects.get_or_create(name=f'Example medicine {k} (fictional)',brand='Demo',strength='Demo strength',manufacturer='Fictional manufacturer',formulation='Demo',defaults={'category':category,'description':'Fictional demonstration record, not actual medicine stock.'})
                ShopInventory.objects.get_or_create(shop=shop,medicine=m,defaults={'quantity':k*5,'mrp':Decimal('100.00'),'price':Decimal('80.00')})
            self.stdout.write('Fictional demo OTP mobiles: 9999999997 (customer), 9999999998 (partner). Codes printed to local server console.')
        self.stdout.write(self.style.SUCCESS('Medigo setup data is ready.'))
def ShopSubscriptionExists(shop):
    from apps.subscriptions.models import ShopSubscription
    return ShopSubscription.objects.filter(shop=shop).exists()
