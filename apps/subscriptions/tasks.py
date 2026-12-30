from celery import shared_task
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from apps.subscriptions.models import ShopSubscription
from apps.notifications.models import Notification
from apps.core.services import audit
@shared_task
def maintain_subscriptions():
    for s in ShopSubscription.objects.select_related('shop__owner','plan'):
        days=s.days_left
        if days in (7,3,1) or not s.eligible:
            kind=f'{days}d' if s.eligible else 'expired'
            n,created=Notification.objects.get_or_create(dedupe=f'sub:{s.pk}:{s.ends.isoformat()}:{kind}',defaults=dict(user=s.shop.owner,title='Subscription reminder',body=f'{s.plan.name}: {days} days remaining.' if s.eligible else 'Your subscription access has ended. Renew to restore listings.'))
            if created:
                audit(None,'subscription_'+kind,s.shop.pk)
                if s.shop.owner.notification_email and s.shop.owner.email:
                    send_mail(n.title,n.body,settings.DEFAULT_FROM_EMAIL,[s.shop.owner.email],fail_silently=True)
