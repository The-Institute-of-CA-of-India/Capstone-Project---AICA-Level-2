from django.core.management.base import BaseCommand
from desk import collector
from desk.models import Client, SendLog, Source, Update
class Command(BaseCommand):
    help = "Removes sample data and sets up the live sources. Safe to run again."
    def handle(self, *args, **opts):
        SendLog.objects.filter(updates__is_sample=True).delete()
        for u in Update.objects.filter(is_sample=True):
            if u.pdf:
                u.pdf.delete(save=False)
            u.delete()
        Client.objects.filter(is_sample=True).delete()
        collector.ensure_sources()
        self.stdout.write("Sample data removed. Your own entries are kept.")
