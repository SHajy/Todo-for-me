from getpass import getpass

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create the single owner account (this app is single-user)."

    def add_arguments(self, parser):
        parser.add_argument("--username")
        parser.add_argument("--password")

    def handle(self, *args, **opts):
        User = get_user_model()
        if User.objects.exists():
            raise CommandError("An owner account already exists.")
        username = opts["username"] or input("Username: ").strip()
        password = opts["password"] or getpass("Password: ")
        if not username or not password:
            raise CommandError("Username and password are required.")
        if not opts["password"] and getpass("Password (again): ") != password:
            raise CommandError("Passwords do not match.")
        User.objects.create_superuser(username=username, password=password)
        self.stdout.write(self.style.SUCCESS(f"Owner '{username}' created."))
