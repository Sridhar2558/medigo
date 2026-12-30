from django.test import TestCase,override_settings,Client
from django.urls import reverse
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.contrib.auth.hashers import make_password
from django.utils import timezone
from django.core.files.storage import FileSystemStorage
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
import hashlib,hmac,json,io
from apps.accounts.models import User,OTPChallenge
from apps.shops.models import MedicalShop,LicenseDocument,ShopStaff
from apps.medicines.models import MedicineMaster,ShopInventory,ImportBatch,ShopOffer
from apps.subscriptions.models import SubscriptionPlan,ShopSubscription
from apps.payments.models import PaymentTransaction,PaymentEvent
from apps.favorites.models import FavoriteShop
from apps.reviews.models import Review,ReportIncorrectData
from apps.core.models import AuditLog,SupportTicket
from apps.core.services import activate,entitlement,visible_inventory,terms
from apps.notifications.models import Notification
from apps.core.context import NAV
class Flows(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_medigo',verbosity=0)
        cls.admin=User.objects.create_superuser('rootadmin','admin@example.invalid','TestPass!12345')
        cls.customer=User.objects.create_user('customer',role='customer',first_name='Test',city='Test City')
        cls.partner=User.objects.create_user('partner',role='partner')
        cls.other=User.objects.create_user('other',role='partner')
        cls.shop=cls.make_shop(cls.partner,'one')
        cls.shop2=cls.make_shop(cls.other,'two')
        cls.med=MedicineMaster.objects.create(name='Fictional Medicine',strength='TEST',manufacturer='Fictional')
        cls.inv=ShopInventory.objects.create(shop=cls.shop,medicine=cls.med,quantity=10,mrp=100,price=80)
        cls.inv2=ShopInventory.objects.create(shop=cls.shop2,medicine=cls.med,quantity=5,mrp=100,price=90)
        cls.plan=SubscriptionPlan.objects.get(code='premium')
        activate(cls.shop,cls.plan,'Test')
        activate(cls.shop2,cls.plan,'Test')
    @classmethod
    def make_shop(cls,user,suffix,status='approved'):
        return MedicalShop.objects.create(owner=user,name='Fictional Pharmacy '+suffix,owner_name='Test',phone='0000000000',email='demo@example.invalid',address='Example street',city='Test City',district='Test',state='Test',pin='123456',license_number='test-'+suffix,registration_number='reg-'+suffix,license_valid_until=timezone.localdate()+timedelta(days=365),pharmacist='Test',status=status)
    def sign(self,user): self.client.force_login(user)
    def test_admin_navigation(self):
        self.sign(self.admin)
        for label,url in NAV['admin']:
            with self.subTest(url=url):self.assertEqual(self.client.get(reverse(url)).status_code,200)
    def test_partner_navigation(self):
        self.sign(self.partner)
        for label,url in NAV['partner']:
            with self.subTest(url=url):self.assertEqual(self.client.get(reverse(url)).status_code,200)
    def test_customer_navigation(self):
        self.sign(self.customer)
        for label,url in NAV['customer']:
            with self.subTest(url=url):self.assertEqual(self.client.get(reverse(url)).status_code,200)
    def test_roles(self):
        self.sign(self.customer);self.assertEqual(self.client.get(reverse('admin-shops')).status_code,403);self.assertEqual(self.client.get(reverse('partner-inventory')).status_code,403)
        self.sign(self.partner);self.assertEqual(self.client.get(reverse('admin-medicines')).status_code,403);self.assertEqual(self.client.get(reverse('customer-search')).status_code,403)
    def test_ownership(self):
        self.sign(self.partner);self.assertEqual(self.client.get(reverse('partner-inventory-edit',args=[self.inv2.pk])).status_code,404)
    def test_guest_redirect(self):
        self.assertEqual(self.client.get(reverse('admin-shops')).status_code,302)
    def test_search_eligibility(self):
        self.sign(self.customer);url=reverse('customer-search')+'?q=Fictional'
        self.assertContains(self.client.get(url),self.shop.name)
        self.shop.status='suspended';self.shop.save()
        r=self.client.get(url);self.assertNotContains(r,self.shop.name);self.assertContains(r,self.shop2.name)
    def test_expiry(self):
        s=self.shop.subscription;s.ends=timezone.now()-timedelta(days=4);s.save()
        self.sign(self.customer);self.assertNotContains(self.client.get(reverse('customer-search')),self.shop.name)
        self.sign(self.partner);self.assertEqual(self.client.get(reverse('partner-inventory')).status_code,403)
    def test_stock(self):
        self.inv.quantity=0;self.inv.save();self.sign(self.customer)
        self.assertNotContains(self.client.get(reverse('customer-search')),self.shop.name)
    def test_price_validation(self):
        self.sign(self.partner)
        r=self.client.post(reverse('partner-inventory-edit',args=[self.inv.pk]),{'medicine':self.med.pk,'quantity':8,'mrp':100,'price':101,'low_threshold':5,'active':'on'})
        self.assertContains(r,'cannot exceed MRP');self.inv.refresh_from_db();self.assertEqual(self.inv.price,80)
    def test_inventory_edit(self):
        self.sign(self.partner)
        r=self.client.post(reverse('partner-inventory-edit',args=[self.inv.pk]),{'medicine':self.med.pk,'quantity':8,'mrp':100,'price':75,'low_threshold':5,'active':'on'})
        self.assertEqual(r.status_code,302);self.inv.refresh_from_db();self.assertEqual(self.inv.price,75);self.assertTrue(AuditLog.objects.filter(action='inventory_updated').exists())
    def test_limit(self):
        s=self.shop.subscription;s.terms={**s.terms,'products':1};s.save()
        new=MedicineMaster.objects.create(name='Another fictional',strength='T',manufacturer='Fictional')
        self.sign(self.partner)
        r=self.client.post(reverse('partner-inventory-add'),{'medicine':new.pk,'quantity':5,'price':2,'mrp':4,'low_threshold':2,'active':'on'});self.assertContains(r,'product limit')
        self.assertEqual(self.shop.inventory.count(),1)
    def test_downgrade_visibility(self):
        m=MedicineMaster.objects.create(name='Another fictional',strength='T',manufacturer='Fictional');ShopInventory.objects.create(shop=self.shop,medicine=m,mrp=10,price=8,quantity=1)
        s=self.shop.subscription;s.terms={**s.terms,'products':1};s.save()
        self.assertEqual(visible_inventory(self.shop).count(),1)
    def test_favorite(self):
        self.sign(self.customer);url=reverse('customer-save-shop',args=[self.shop.pk]);self.client.post(url);self.assertTrue(FavoriteShop.objects.filter(user=self.customer,shop=self.shop).exists());self.client.post(url);self.assertFalse(FavoriteShop.objects.exists())
    def test_review(self):
        self.sign(self.customer);url=reverse('customer-review',args=[self.shop.pk]);self.assertEqual(self.client.post(url,{'rating':4,'comment':'Test'}).status_code,302);self.client.post(url,{'rating':5,'comment':'Updated'});self.assertEqual(Review.objects.count(),1);self.assertEqual(Review.objects.first().rating,5)
    def test_report(self):
        self.sign(self.customer);r=self.client.post(reverse('customer-report'),{'shop':self.shop.pk,'medicine':self.med.pk,'kind':'price','comment':'Test inaccurate'});self.assertEqual(r.status_code,302);report=ReportIncorrectData.objects.get()
        self.sign(self.admin);self.client.post(reverse('admin-report-edit',args=[report.pk]),{'status':'resolved','resolution':'Test checked'});report.refresh_from_db();self.assertEqual(report.status,'resolved');self.assertTrue(Notification.objects.filter(user=self.customer).exists())
    def test_import_preview_and_confirm(self):
        self.sign(self.partner)
        f=SimpleUploadedFile('test.csv',f'medicine_id,quantity,mrp,price\n{self.med.pk},19,100,70\n'.encode())
        r=self.client.post(reverse('partner-import-upload'),{'document':f});self.assertEqual(r.status_code,302);batch=ImportBatch.objects.get();self.assertEqual(batch.errors,[]);self.inv.refresh_from_db();self.assertEqual(self.inv.quantity,10)
        r=self.client.post(reverse('partner-import-preview',args=[batch.pk]));self.assertEqual(r.status_code,302);self.inv.refresh_from_db();self.assertEqual(self.inv.quantity,19)
        batch.refresh_from_db();self.assertEqual(batch.status,'imported')
    def test_invalid_import(self):
        self.sign(self.partner);f=SimpleUploadedFile('bad.csv',f'medicine_id,quantity,mrp,price\n{self.med.pk},-1,100,150\n'.encode())
        self.client.post(reverse('partner-import-upload'),{'document':f});b=ImportBatch.objects.get();self.assertTrue(b.errors);self.client.post(reverse('partner-import-preview',args=[b.pk]));self.inv.refresh_from_db();self.assertEqual(self.inv.quantity,10)
    def test_staff_entitlements(self):
        staff=User.objects.create_user('staff',role='partner',password='TestPass!1234');ShopStaff.objects.create(user=staff,shop=self.shop,inventory=True,offers=False)
        self.sign(staff);self.assertEqual(self.client.get(reverse('partner-inventory')).status_code,200);self.assertEqual(self.client.get(reverse('partner-offers')).status_code,403);self.assertEqual(self.client.get(reverse('partner-subscription')).status_code,403);self.assertEqual(self.client.get(reverse('partner-inventory-edit',args=[self.inv2.pk])).status_code,404)
    def test_trial_initial_approval(self):
        user=User.objects.create_user('newpartner',role='partner');shop=self.make_shop(user,'new','pending')
        LicenseDocument.objects.create(shop=shop,label='Test license',document='licenses/test.pdf')
        self.sign(self.admin)
        self.assertEqual(self.client.post(reverse('admin-shop-decision',args=[shop.pk]),{'status':'approved','reason':'Test approved'}).status_code,302)
        self.assertEqual(shop.subscription.plan.code,'trial');end=shop.subscription.ends
        self.client.post(reverse('admin-shop-decision',args=[shop.pk]),{'status':'approved','reason':'Test again'})
        self.assertEqual(ShopSubscription.objects.get(shop=shop).ends,end)
    def test_notification_ownership(self):
        n=Notification.objects.create(user=self.other,title='Private',body='Test')
        self.sign(self.customer);self.assertEqual(self.client.get(reverse('notification',args=[n.pk])).status_code,404)
    def test_support(self):
        self.sign(self.customer);self.client.post(reverse('support-new'),{'subject':'Test','body':'Help'})
        t=SupportTicket.objects.get();self.sign(self.partner);self.assertEqual(self.client.get(reverse('support-detail',args=[t.pk])).status_code,404)
        self.sign(self.admin);self.assertEqual(self.client.post(reverse('support-detail',args=[t.pk]),{'body':'Resolved','status':'closed','priority':'normal'}).status_code,302);t.refresh_from_db();self.assertEqual(t.status,'closed')
    def test_otp(self):
        ch=OTPChallenge.objects.create(mobile='9999999991',role='customer',digest=make_password('123456'))
        session=self.client.session;session['otp']=ch.pk;session.save()
        self.assertEqual(self.client.post(reverse('otp'),{'code':'123456'}).status_code,302)
        self.assertTrue(User.objects.filter(mobile='9999999991',verified=True).exists())
        ch.refresh_from_db();self.assertTrue(ch.consumed)
    def test_otp_expiry(self):
        ch=OTPChallenge.objects.create(mobile='9999999991',role='customer',digest=make_password('123456'));OTPChallenge.objects.filter(pk=ch.pk).update(created=timezone.now()-timedelta(minutes=6))
        session=self.client.session;session['otp']=ch.pk;session.save()
        self.assertContains(self.client.post(reverse('otp'),{'code':'123456'}),'expired');self.assertFalse(User.objects.filter(mobile='9999999991').exists())
    @override_settings(RAZORPAY_WEBHOOK_SECRET='test-secret')
    def test_webhook(self):
        plan=SubscriptionPlan.objects.get(code='basic');t=PaymentTransaction.objects.create(shop=self.shop,plan=plan,plan_name=plan.name,amount=49900,duration=30,terms=terms(plan),order_id='order_test')
        d={'event':'payment.captured','payload':{'payment':{'entity':{'order_id':'order_test','id':'pay_test','amount':49900,'currency':'INR','status':'captured'}}}}
        raw=json.dumps(d).encode();signature=hmac.new(b'test-secret',raw,hashlib.sha256).hexdigest()
        url=reverse('payment-webhook')
        self.assertEqual(self.client.post(url,data=raw,content_type='application/json',HTTP_X_RAZORPAY_SIGNATURE='bad').status_code,400)
        self.assertEqual(self.client.post(url,data=raw,content_type='application/json',HTTP_X_RAZORPAY_SIGNATURE=signature).status_code,200);t.refresh_from_db();self.assertEqual(t.status,'paid')
        end=ShopSubscription.objects.get(shop=self.shop).ends
        self.client.post(url,data=raw,content_type='application/json',HTTP_X_RAZORPAY_SIGNATURE=signature);self.assertEqual(ShopSubscription.objects.get(shop=self.shop).ends,end);self.assertEqual(PaymentEvent.objects.count(),1)
        self.sign(self.partner);self.assertEqual(self.client.get(reverse('receipt',args=[t.pk])).status_code,200)
    def test_exports(self):
        self.sign(self.admin)
        for fmt in ('csv','xlsx','pdf'):
            self.assertEqual(self.client.get(reverse('admin-export',args=['shops',fmt])).status_code,200)
    def test_public(self):
        for name in ('home','password_reset'):
            self.assertEqual(self.client.get(reverse(name)).status_code,200)
        for role in ('customer','partner','admin'):
            self.assertEqual(self.client.get(reverse('login',args=[role])).status_code,200)
    def test_location_fallback(self):
        self.sign(self.customer);self.assertEqual(self.client.post(reverse('customer-location'),{'city':'Other','pin':'','radius':10}).status_code,302);self.assertNotContains(self.client.get(reverse('customer-search')),self.shop.name)
    def test_offer_cap(self):
        self.sign(self.partner);today=timezone.localdate();r=self.client.post(reverse('partner-offer-add'),{'title':'Offer','discount':10,'starts':today,'ends':today+timedelta(days=3),'terms':'Test terms','active':'on'});self.assertEqual(r.status_code,302);self.assertEqual(ShopOffer.objects.count(),1)
    def test_enterprise_api_key(self):
        from apps.shops.models import IntegrationKey
        plan=SubscriptionPlan.objects.get(code='enterprise');activate(self.shop,plan,'Test')
        self.sign(self.partner);r=self.client.post(reverse('partner-integration-create'),{'label':'Test'})
        self.assertEqual(r.status_code,302)
        token=self.client.session['new_integration_key'];key=IntegrationKey.objects.get()
        self.assertNotEqual(key.digest,token)
        response=Client().get(reverse('integration-inventory'),HTTP_AUTHORIZATION='Bearer '+token)
        self.assertEqual(response.status_code,200);self.assertEqual(len(response.json()['inventory']),1)
        self.client.post(reverse('partner-integration-revoke',args=[key.pk]))
        self.assertEqual(Client().get(reverse('integration-inventory'),HTTP_AUTHORIZATION='Bearer '+token).status_code,401)
    def test_demand_aggregation(self):
        from apps.analytics.models import MedicineDemand
        self.sign(self.customer);self.client.get(reverse('customer-search')+'?q=Fictional')
        self.assertEqual(MedicineDemand.objects.filter(shop=self.shop,medicine=self.med).get().count,1)
    def test_trial_visibility(self):
        trial=SubscriptionPlan.objects.get(code='trial')
        s=activate(self.shop,trial,'Trial test');s.ends=timezone.now()-timedelta(seconds=1);s.save()
        self.assertIsNone(entitlement(self.shop))
    def test_audit_export_read_only(self):
        self.sign(self.admin);self.assertEqual(self.client.get(reverse('admin-audit')).status_code,200)
        self.assertEqual(self.client.get(reverse('admin-export',args=['audit','csv'])).status_code,200)
    def test_manager_priority(self):
        from apps.core.models import ManagerAssignment
        ManagerAssignment.objects.create(shop=self.shop,manager=self.admin)
        self.sign(self.partner)
        self.client.post(reverse('support-new'),{'subject':'Priority test','body':'Test'})
        ticket=SupportTicket.objects.get()
        self.assertEqual(ticket.priority,'high');self.assertEqual(ticket.assigned,self.admin)
