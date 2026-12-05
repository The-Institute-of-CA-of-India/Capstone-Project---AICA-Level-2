import json
from getpass import getpass
from django.core.management.base import BaseCommand
from desk import ai
class Command(BaseCommand):
    help = "Stores the free Gemini API key in the data folder."
    def handle(self, *args, **opts):
        cfg = ai.config()
        cfg["key"] = getpass("Paste the API key and press Enter (nothing shows; leave empty to remove): ").strip()
        (ai.settings.DATA_DIR / "ai.json").write_text(json.dumps(cfg))
        if not cfg["key"]:
            self.stdout.write("Key removed.")
            return
        try:
            ai.ask('Reply with the JSON object {"ok": "yes"}')
            self.stdout.write("The key works.")
        except ai.AIError as e:
            self.stdout.write(f"Saved, but the test failed: {e}")
