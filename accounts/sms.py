"""SMS sending. Swap the backend with the SMS_BACKEND setting when a real provider is chosen."""
import logging

from django.conf import settings
from django.utils.module_loading import import_string

logger = logging.getLogger(__name__)


class ConsoleSMSBackend:
    """Development backend: prints the message instead of sending it."""

    def send(self, phone: str, message: str) -> None:
        print(f'\n[SMS -> {phone}] {message}\n')


def send_sms(phone: str, message: str) -> None:
    backend = import_string(settings.SMS_BACKEND)()
    backend.send(phone, message)
