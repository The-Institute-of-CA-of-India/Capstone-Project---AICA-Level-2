from cryptography.fernet import Fernet
from django.conf import settings
from django.db import models

class EncryptedField(models.TextField):
    """Text stored encrypted in the database."""
    def get_prep_value(self, value):
        if not value:
            return ""
        return Fernet(settings.FIELD_KEY).encrypt(value.encode()).decode()
    def from_db_value(self, value, expression, connection):
        if not value:
            return ""
        return Fernet(settings.FIELD_KEY).decrypt(value.encode()).decode()
