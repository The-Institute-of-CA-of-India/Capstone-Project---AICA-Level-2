from getpass import getpass
from django.conf import settings
from django.core.management.base import BaseCommand
from desk import backup
class Command(BaseCommand):
    help = "Sets up encrypted backups (first time) and makes one now."
    def handle(self, *args, **opts):
        data = settings.DATA_DIR
        change = not backup.state(data)["set_up"] or input("Change backup folder or password? (y/N): ").lower() == "y"
        try:
            if change:
                folder = input("Folder for backups (for example a pen drive or a second disk): ").strip().strip('"')
                if not folder:
                    return
                self.stdout.write("Choose a backup password and write it down. Without it a backup cannot be opened.")
                password = getpass("Backup password, 10 characters or more (nothing shows): ")
                if password != getpass("Type it again: "):
                    self.stdout.write("The two entries differ. Nothing changed.")
                    return
                backup.setup(data, folder, password)
            self.stdout.write(f"Backup written: {backup.make(data)}")
        except (backup.BackupError, OSError) as e:
            self.stdout.write(f"Not done: {e}")
