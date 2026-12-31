"""Write credentials to the ignored .env, never stdout or source code."""
from getpass import getpass
from pathlib import Path
import re
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from dotenv import dotenv_values, set_key


class Command(BaseCommand):
    help = "Configure Razorpay keys locally without embedding them in the application."

    def handle(self, *args, **options):
        env = Path(settings.BASE_DIR) / ".env"
        if not env.exists():
            env.write_text((Path(settings.BASE_DIR) / ".env.example").read_text(), encoding="utf-8")
        existing = dotenv_values(env)
        # Do not display previously stored secret values.
        key = input("Razorpay Key ID (rzp_test_... or rzp_live_...): ").strip()
        if not re.fullmatch(r"rzp_(test|live)_[A-Za-z0-9]+", key):
            raise CommandError("Invalid Razorpay Key ID format.")
        secret = getpass("Razorpay Key Secret (hidden): ").strip()
        if not secret or any(c in secret for c in "\r\n"):
            raise CommandError("A valid Key Secret is required.")
        if key.startswith("rzp_live_"):
            confirm = input("LIVE credentials can collect real payments. Type ENABLE LIVE to continue: ").strip()
            if confirm != "ENABLE LIVE":
                raise CommandError("Live configuration cancelled.")
        webhook = getpass("Webhook secret (optional; Enter to keep the current value): ").strip()
        set_key(str(env), "RAZORPAY_KEY_ID", key)
        set_key(str(env), "RAZORPAY_KEY_SECRET", secret)
        if webhook:
            set_key(str(env), "RAZORPAY_WEBHOOK_SECRET", webhook)
        elif not existing.get("RAZORPAY_WEBHOOK_SECRET"):
            set_key(str(env), "RAZORPAY_WEBHOOK_SECRET", "")
        self.stdout.write(self.style.SUCCESS("Razorpay credentials saved locally. Restart the Django server."))
