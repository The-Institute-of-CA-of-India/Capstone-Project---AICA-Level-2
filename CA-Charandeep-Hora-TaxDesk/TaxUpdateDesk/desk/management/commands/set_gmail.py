from getpass import getpass
from django.core.management.base import BaseCommand
from desk import mailer
class Command(BaseCommand):
    help = "Stores the firm's Gmail address and app password (encrypted) and sends a test email."
    def handle(self, *args, **opts):
        address = input("Firm Gmail address (leave empty to cancel): ").strip()
        if not address:
            return
        password = "".join(getpass("Paste the 16-letter APP password and press Enter (nothing shows): ").split())
        if len(password) != 16:
            self.stdout.write("An app password has 16 letters. Do not use your normal Gmail password. Nothing saved.")
            return
        mailer.save(address, password)
        try:
            with mailer.connection() as send:
                send(address, "Tax Update Desk: test email", "Gmail sending is working.")
            self.stdout.write(f"Saved. A test email was sent to {address}.")
        except mailer.MailError as e:
            self.stdout.write(f"Saved, but the test failed: {e}")
