from django.core.management.base import BaseCommand
from desk import jobs
class Command(BaseCommand):
    help = "Runs one collection check and shows the result."
    def handle(self, *args, **opts):
        self.stdout.write("Importing the files saved by your download tool. This can take a few minutes...")
        jobs.cycle()
