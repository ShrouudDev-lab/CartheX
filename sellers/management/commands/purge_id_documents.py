from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from sellers.models import SellerProfile


class Command(BaseCommand):
    help = 'Delete ID files whose retention period has ended (decision history is kept).'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        due = SellerProfile.objects.filter(docs_expire_at__lte=timezone.now(), documents__isnull=False).distinct()
        count = 0
        for profile in due:
            n = profile.documents.count()
            if not opts['dry_run']:
                with transaction.atomic():
                    profile.delete_documents()
            count += n
        self.stdout.write(f"{'Would delete' if opts['dry_run'] else 'Deleted'} {count} document(s).")
