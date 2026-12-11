from typing import Any

from django.core.management.base import BaseCommand
from django.utils import timezone

from api.models import WorkflowRun

RETENTION_DAYS = 30


class Command(BaseCommand):
    help = "Delete workflow runs older than 30 days."

    def handle(self, *args: Any, **options: Any) -> None:
        cutoff = timezone.now() - timezone.timedelta(days=RETENTION_DAYS)
        expired = WorkflowRun.objects.filter(created__lt=cutoff)
        count = expired.count()
        expired.delete()
        self.stdout.write(f"Deleted {count} expired workflow runs.")
