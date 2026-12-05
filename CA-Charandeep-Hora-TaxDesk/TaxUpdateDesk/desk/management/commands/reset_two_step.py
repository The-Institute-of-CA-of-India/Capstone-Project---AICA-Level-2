from django.core.management.base import BaseCommand
from desk.models import TwoStep
class Command(BaseCommand):
    help = "Clears two-step sign-in for one user, who then sets it up again."
    def handle(self, *args, **opts):
        name = input("User name whose two-step sign-in should be reset: ").strip()
        count, _ = TwoStep.objects.filter(user__username=name).delete()
        self.stdout.write("Reset. Sign in and set it up again at once." if count else "Nothing to reset for that name.")
