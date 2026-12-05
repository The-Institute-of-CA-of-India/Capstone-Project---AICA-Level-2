from getpass import getpass
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import BaseCommand

class Command(BaseCommand):
    help = "First-time setup: database, sample data and the first Admin."

    def handle(self, *args, **opts):
        call_command("migrate", verbosity=0)
        call_command("seed_sample")
        if User.objects.filter(is_staff=True).exists():
            self.stdout.write("An Admin already exists.")
            return
        name = ""
        while not name:
            name = input("Choose an Admin user name: ").strip()
        while True:
            pw = getpass("Choose a password (at least 6 characters; nothing shows as you type): ")
            if pw != getpass("Type it again: "):
                self.stdout.write("The two entries differ.")
                continue
            try:
                validate_password(pw)
                break
            except ValidationError as e:
                self.stdout.write(" ".join(e.messages))
        User.objects.create_user(name, password=pw, is_staff=True)
        self.stdout.write("Setup complete.")
