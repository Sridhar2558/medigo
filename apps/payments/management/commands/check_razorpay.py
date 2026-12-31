from django.core.management.base import BaseCommand, CommandError
from apps.payments import gateway


class Command(BaseCommand):
    help = "Check Razorpay API key authentication (read-only; no orders or charges)."

    def handle(self, *args, **options):
        try:
            gateway.check_credentials()
        except gateway.GatewayUnavailable as exc:
            raise CommandError("Razorpay credential check failed. Confirm keys, mode and internet access.") from exc
        self.stdout.write(self.style.SUCCESS(f"Razorpay API authentication succeeded ({gateway.mode()} mode)."))
