from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from api.models import UploadTask
from api.tests.fixtures import organisation

organisation


@pytest.mark.django_db
def test_uploadtasks_cleanup_skips_below_1000_and_retains_1000(organisation):
    old_date = timezone.now() - timedelta(days=31)

    def create_old_tasks(count):
        UploadTask.objects.bulk_create(
            [
                UploadTask(
                    data_owner=organisation,
                    bro_domain="GMN",
                    project_number="1",
                    registration_type="GMN_StartRegistration",
                    request_type="registration",
                )
                for _ in range(count)
            ]
        )
        UploadTask.objects.filter(data_owner=organisation).update(created=old_date)

    create_old_tasks(999)
    call_command("uploadtasks_cleanup")
    assert UploadTask.objects.filter(data_owner=organisation).count() == 999

    create_old_tasks(2)
    call_command("uploadtasks_cleanup")
    assert UploadTask.objects.filter(data_owner=organisation).count() == 1000
