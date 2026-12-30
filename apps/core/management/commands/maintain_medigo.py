from django.core.management.base import BaseCommand
from apps.subscriptions.tasks import maintain_subscriptions
class Command(BaseCommand):
    help='Send due subscription reminders and log expired access.'
    def handle(self,*args,**options):
        maintain_subscriptions()
        self.stdout.write(self.style.SUCCESS('Subscription maintenance completed.'))
