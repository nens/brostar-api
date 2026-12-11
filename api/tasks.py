import logging
import random
from datetime import UTC, timedelta
from email.utils import parsedate_to_datetime
from logging import getLogger
from threading import Event, Thread
from uuid import uuid4

from celery import chain, shared_task
from django.db import close_old_connections, transaction
from django.db.models import F, Q
from django.utils import timezone
from requests.exceptions import HTTPError

import api.models as api_models
from api.bro_import import bulk_import, config
from api.bro_upload import utils
from api.bro_upload.gar_bulk_upload import GARBulkUploader
from api.bro_upload.gld_bulk_upload import GLDBulkUploader
from api.bro_upload.gmn_bulk_upload import GMNBulkUploader
from api.bro_upload.object_upload import (
    XMLGenerator,
)

logger = logging.getLogger("general")


logger = getLogger(__name__)

DUPLICATE_DELIVERY_FILENAME_SUFFIX = "_delivery_filename_suffix"


def _xml_upload_failure_message(error_detail: str | None) -> str:
    message = "Het XML-bestand kon niet aan de levering worden toegevoegd."
    if error_detail:
        message = f"{message} Reden: {error_detail}"
    return message


def _prepare_duplicate_delivery_retry(
    upload_task: api_models.UploadTask, error_detail: str | None
) -> bool:
    if not error_detail or "is al eerder geleverd in leveringen:" not in error_detail:
        return False

    current_suffix = upload_task.metadata.get(DUPLICATE_DELIVERY_FILENAME_SUFFIX, 0)
    if not isinstance(current_suffix, int) or current_suffix < 0:
        current_suffix = 0

    upload_task.metadata[DUPLICATE_DELIVERY_FILENAME_SUFFIX] = current_suffix + 1
    upload_task.status = "PENDING"
    upload_task.log = (
        "Het bestand is al eerder geleverd. De levering wordt opnieuw geprobeerd "
        "met een aangepaste bestandsnaam."
    )
    upload_task.save(update_fields=["metadata", "status", "log"])
    return True


@shared_task(queue="upload")
def validate_xml_file_task(upload_task_instance_uuid: str):
    upload_task_instance = api_models.UploadTask.objects.get(
        uuid=upload_task_instance_uuid
    )
    bro_username = upload_task_instance.data_owner.bro_user_token
    bro_password = upload_task_instance.data_owner.bro_user_password

    generator = XMLGenerator(
        upload_task_instance.registration_type,
        upload_task_instance.request_type,
        upload_task_instance.metadata,
        upload_task_instance.sourcedocument_data,
    )
    xml = generator.create_xml_file()
    if generator.status == "FAILED":
        upload_task_instance.status = "FAILED"
        upload_task_instance.log = generator.error_message
        upload_task_instance.save(update_fields=["status", "log"])
        logger.info(f"Error generating XML file: {generator.error_message}")
        return None

    validation_response = utils.validate_xml_file(
        xml,
        bro_username,
        bro_password,
        upload_task_instance.project_number,
    )

    # Clean up memory
    del generator
    del xml

    context = {
        "upload_task_instance_uuid": upload_task_instance_uuid,
    }

    if validation_response["status"] != "VALIDE" and validation_response["errors"] != [
        "U bent niet als dataleverancier van dit object geregistreerd."
    ]:
        upload_task_instance.progress = 50.0
        errors = validation_response["errors"]
        upload_task_instance.log = (
            errors[0]
            if errors == [utils.INVALID_BRO_CREDENTIALS_ERROR]
            else "XML is niet geldig"
        )
        upload_task_instance.status = "FAILED"
        upload_task_instance.bro_errors = errors
        upload_task_instance.save(
            update_fields=["progress", "log", "status", "bro_errors"]
        )
        logger.info(
            f"Errors tijdens het valideren van het XML bestand: {validation_response['errors']}"
        )
        return None
    elif validation_response.get("errors") == [
        "U bent niet als dataleverancier van dit object geregistreerd."
    ]:
        upload_task_instance.bro_errors = validation_response["errors"]

    upload_task_instance.progress = 50.0
    upload_task_instance.log = "XML is succesvol gevalideerd"
    upload_task_instance.save(update_fields=["progress", "log", "bro_errors"])
    return context


@shared_task(queue="upload")
def deliver_xml_file_task(context):
    if context is None:
        return None

    upload_task_instance = api_models.UploadTask.objects.get(
        uuid=context["upload_task_instance_uuid"]
    )
    bro_username = upload_task_instance.data_owner.bro_user_token
    bro_password = upload_task_instance.data_owner.bro_user_password
    if not bro_username or not bro_password:
        upload_task_instance.status = "FAILED"
        upload_task_instance.bro_errors = (
            '["BRO Tokens niet opgegeven in de profiel pagina"]'
        )
        upload_task_instance.save(update_fields=["status", "bro_errors"])
        return None

    upload = utils.create_upload_url(
        bro_username,
        bro_password,
        upload_task_instance.project_number,
    )
    if upload["status"] != "OK":
        upload_task_instance.status = "FAILED"
        upload_task_instance.log = f"Error tijdens het maken van de upload URL: {upload.get('errors', 'Unknown error')}"
        upload_task_instance.save(update_fields=["status", "log"])
        return None

    generator = XMLGenerator(
        upload_task_instance.registration_type,
        upload_task_instance.request_type,
        upload_task_instance.metadata,
        upload_task_instance.sourcedocument_data,
    )
    xml = generator.create_xml_file()
    if generator.status == "FAILED":
        upload_task_instance.status = "FAILED"
        upload_task_instance.log = generator.error_message
        upload_task_instance.save(update_fields=["status", "log"])
        logger.info(f"Error generating XML file: {generator.error_message}")
        return None

    upload_url = upload["upload_url"]
    upload_location, error_detail = utils.add_xml_to_upload(
        xml,
        upload_url,
        bro_username,
        bro_password,
        filename_suffix=upload_task_instance.metadata.get(
            DUPLICATE_DELIVERY_FILENAME_SUFFIX, 0
        ),
    )

    # Clean up memory
    del generator
    del xml

    if not upload_location:
        if _prepare_duplicate_delivery_retry(upload_task_instance, error_detail):
            return None
        upload_task_instance.status = "FAILED"
        upload_task_instance.log = _xml_upload_failure_message(error_detail)
        upload_task_instance.save(update_fields=["status", "log"])
        return None

    delivery_url = utils.create_delivery(
        upload_url,
        bro_username,
        bro_password,
        upload_task_instance.project_number,
    )
    upload_task_instance.bro_delivery_url = delivery_url
    upload_task_instance.progress = 75.0
    upload_task_instance.log = "XML aangeleverd."
    upload_task_instance.save(update_fields=["progress", "log", "bro_delivery_url"])
    context["delivery_url"] = delivery_url
    return context


class DeliveryNotReadyError(Exception):
    """Raised when delivery status check should be retried"""

    pass


@shared_task(
    bind=True,
    queue="upload",
    autoretry_for=(DeliveryNotReadyError,),
    retry_backoff=5,  # Factor in seconds (first retry: 5s, second: 10s, third: 20s, etc.)
    retry_jitter=False,  # Set False to disable randomization (use exact values: 5s, 10s, 20s)
    max_retries=10,  # Total retry time will be around 5s + 10s + 20s + 40s + 80s + 160s + 320s + 640s + 1280s + 2560s = ~1.5 hours
)
def check_delivery_status_task(self, context):
    if context is None:
        return None

    upload_task_instance = api_models.UploadTask.objects.get(
        uuid=context["upload_task_instance_uuid"]
    )
    bro_username = upload_task_instance.data_owner.bro_user_token
    bro_password = upload_task_instance.data_owner.bro_user_password
    delivery_info = utils.check_delivery_status(
        context["delivery_url"], bro_username, bro_password
    )
    if not delivery_info:
        upload_task_instance.log = "Bij het controleren van de levering, geen informatie op kunnen halen. Probeer het later opnieuw."
        upload_task_instance.save(update_fields=["log"])

    if delivery_info:
        errors = delivery_info.get("brondocuments", [{}])[0].get("errors")

        if errors:
            upload_task_instance.status = "FAILED"
            upload_task_instance.log = "Error after delivery"
            upload_task_instance.bro_errors = f"{errors}"
            upload_task_instance.save(update_fields=["status", "log", "bro_errors"])
            return

        if (
            delivery_info["status"] == "DOORGELEVERD"
            and delivery_info["brondocuments"][0]["status"] == "OPGENOMEN_LVBRO"
        ):
            bro_id = delivery_info["brondocuments"][0]["broId"]
            upload_task_instance.bro_id = bro_id
            upload_task_instance.status = "COMPLETED"
            upload_task_instance.log = f"Upload geslaagd: {bro_id}"
            upload_task_instance.progress = 100.0
            upload_task_instance.save(
                update_fields=["progress", "log", "bro_id", "status"]
            )

            organisation = upload_task_instance.data_owner
            if organisation is not None:
                organisation.request_count += 1
                organisation.save(update_fields=["request_count"])

            return context

    # If not completed and not errors, raise exception to trigger auto-retry
    retry_count = self.request.retries + 1
    total_time = sum(5 * (2 ** (i - 1)) for i in range(retry_count))
    unit = "seconds"

    if total_time > 120:
        total_time = round(total_time / 60, 1)
        unit = "minutes"

    if delivery_info:
        upload_task_instance.log = f"XML aangeleverd: na status controle ({retry_count} - {total_time} {unit}) nog geen uitslag."
        upload_task_instance.save(update_fields=["log"])

    # This will be called automatically when max_retries is exceeded
    if self.request.retries >= self.max_retries:
        upload_task_instance.status = "UNFINISHED"
        upload_task_instance.log = "Na 1,5 uur is er nog geen resultaat bekend. Controleer het later handmatig."
        upload_task_instance.progress = 95.0
        upload_task_instance.save(update_fields=["status", "log", "progress"])
        return  # Don't raise, task ends here

    # Raise custom exception to trigger Celery's automatic retry with backoff
    raise DeliveryNotReadyError(f"Delivery not ready after {retry_count} attempts")


@shared_task(queue="default")
def import_bro_data_task(import_task_instance_uuid: str) -> None:
    """Celery task that imports the data based on a KvK and BRO Domain.

    It is called when a valid POST request is done on the importtask endpoint is done.
    The BulkImporter class is used to handle the whole proces.
    The status and logging of the process can be found in the ImportTask instance.
    """
    try:
        importer = bulk_import.BulkImporter(import_task_instance_uuid)
        importer.run()
    except Exception as e:
        logger.info(f"Error during bulk-import: {e}")


def convert_error_to_bro_error(error_message: str):
    if error_message.__contains__("404 Client Error"):
        return "Projectnummer klopt waarschijnlijk niet. Controleer deze."
    elif error_message.__contains__("401") or error_message.__contains__("403"):
        return "Niet gemachtigd voor object of project. Controleer machtigingen en dataleverancierschap."
    else:
        return error_message


@shared_task(queue="upload")
def handle_task_error(request, exc, traceback, upload_task_instance_uuid, step_name):
    """Handle task errors by updating the UploadTask status and marking it as completed.

    Args:
        request: The request object
        exc: The exception that was raised
        traceback: The traceback
        upload_task_instance_uuid: The UUID of the UploadTask instance
        step_name: The name of the step that failed
    """

    # Get the upload task instance
    upload_task = api_models.UploadTask.objects.get(uuid=upload_task_instance_uuid)

    # Get the exception class and message
    error_type = exc.__class__.__name__
    error_message = str(exc)

    logger.info(f"Error during {step_name}: {error_type} - {error_message}")

    # Update the task status
    upload_task.status = "FAILED"
    upload_task.log = error_message
    upload_task.bro_errors = str([convert_error_to_bro_error(error_message)])
    upload_task.save(update_fields=["status", "log", "bro_errors"])

    # Returning None or False will prevent the chain from continuing
    return None


def upload_task(
    upload_task_instance_uuid: str,
) -> None:
    """Celery chain that:

    1. Creates an XML
    2. Validates the XML to the BRO API
    3. Delivers the XML to the BRO

    It is called when a valid POST request is done on the uploadtask endpoint is done.
    The status and logging of the process can be found in the UploadTask instance.
    """
    # Make sure the upload task does not have pending before starting the async queries.
    task = api_models.UploadTask.objects.get(uuid=upload_task_instance_uuid)
    task.progress = "10"
    task.log = "Upload task started."
    task.save(update_fields=["progress", "log"])

    # Add error handling to each task using .on_error()
    workflow = chain(
        validate_xml_file_task.s(upload_task_instance_uuid)
        .set(queue="upload")
        .on_error(handle_task_error.s(upload_task_instance_uuid, "validate_xml")),
        deliver_xml_file_task.s()
        .set(queue="upload")
        .on_error(handle_task_error.s(upload_task_instance_uuid, "deliver_xml")),
        check_delivery_status_task.s()
        .set(queue="upload")
        .on_error(handle_task_error.s(upload_task_instance_uuid, "check_delivery")),
    )
    workflow.apply_async(queue="upload")


@shared_task(queue="upload")
def validate_and_deliver_raw_xml_task(
    upload_task_uuid: str,
    cache_key: str,
) -> None:
    """Validate and deliver a raw XML file directly to the BRO, bypassing template generation.

    Reads the XML string from Django's cache (keyed by cache_key), forwards it to
    BRO's validation and delivery services, and chains into the standard
    check_delivery_status_task.  The cache entry is always deleted when this task
    finishes, whether it succeeds or fails.
    """
    from django.core.cache import cache

    upload_task = api_models.UploadTask.objects.get(uuid=upload_task_uuid)
    bro_username = upload_task.data_owner.bro_user_token
    bro_password = upload_task.data_owner.bro_user_password

    xml_string = cache.get(cache_key)
    if xml_string is None:
        upload_task.status = "FAILED"
        upload_task.log = (
            "XML data is verlopen of niet gevonden. Upload het bestand opnieuw."
        )
        upload_task.save(update_fields=["status", "log"])
        return

    retry_scheduled = False
    try:
        validation_response = utils.validate_xml_file(
            xml_string,
            bro_username,
            bro_password,
            upload_task.project_number,
        )

        if validation_response["status"] != "VALIDE" and validation_response.get(
            "errors"
        ) != ["U bent niet als dataleverancier van dit object geregistreerd."]:
            upload_task.status = "FAILED"
            upload_task.progress = 50.0
            upload_task.log = "XML is niet geldig"
            upload_task.bro_errors = str(validation_response.get("errors", []))
            upload_task.save(update_fields=["status", "progress", "log", "bro_errors"])
            return

        if validation_response.get("errors") == [
            "U bent niet als dataleverancier van dit object geregistreerd."
        ]:
            upload_task.bro_errors = str(validation_response.get("errors", []))

        upload_task.progress = 50.0
        upload_task.log = "XML is succesvol gevalideerd"
        upload_task.save(update_fields=["progress", "log", "bro_errors"])

        upload = utils.create_upload_url(
            bro_username, bro_password, upload_task.project_number
        )
        if upload["status"] != "OK":
            upload_task.status = "FAILED"
            upload_task.log = f"Error tijdens het maken van de upload URL: {upload.get('errors', 'Unknown error')}"
            upload_task.save(update_fields=["status", "log"])
            return

        upload_url = upload["upload_url"]
        upload_location, error_detail = utils.add_xml_to_upload(
            xml_string,
            upload_url,
            bro_username,
            bro_password,
            filename_suffix=upload_task.metadata.get(
                DUPLICATE_DELIVERY_FILENAME_SUFFIX, 0
            ),
        )
        if not upload_location:
            if _prepare_duplicate_delivery_retry(upload_task, error_detail):
                validate_and_deliver_raw_xml_task.apply_async(
                    args=[upload_task_uuid, cache_key], queue="upload"
                )
                retry_scheduled = True
                return
            upload_task.status = "FAILED"
            upload_task.log = _xml_upload_failure_message(error_detail)
            upload_task.save(update_fields=["status", "log"])
            return

        delivery_url = utils.create_delivery(
            upload_url, bro_username, bro_password, upload_task.project_number
        )
        upload_task.bro_delivery_url = delivery_url
        upload_task.progress = 75.0
        upload_task.log = "XML aangeleverd."
        upload_task.save(update_fields=["progress", "log", "bro_delivery_url"])

        context = {
            "upload_task_instance_uuid": upload_task_uuid,
            "delivery_url": delivery_url,
        }
        check_delivery_status_task.apply_async(args=[context], queue="upload")

    except Exception as e:
        logger.exception(f"Unexpected error in validate_and_deliver_raw_xml_task: {e}")
        upload_task.status = "FAILED"
        upload_task.log = f"Onverwachte fout: {e}"
        upload_task.save(update_fields=["status", "log"])

    finally:
        if not retry_scheduled:
            cache.delete(cache_key)


@shared_task(queue="upload")
def gar_bulk_upload_task(
    bulk_upload_instance_uuid: str,
    fieldwork_upload_file_uuid: str,
    lab_upload_file_uuid: str,
) -> None:
    """Celery task that handles the bulk upload for GAR data after a POST on the bulkupload endpoint."""
    try:
        logger.info(
            f"Starting bulk upload from task with {bulk_upload_instance_uuid}, {fieldwork_upload_file_uuid} and {lab_upload_file_uuid}"
        )
        uploader = GARBulkUploader(
            bulk_upload_instance_uuid,
            fieldwork_upload_file_uuid,
            lab_upload_file_uuid,
        )
        uploader.process()
    except Exception as e:
        logger.info(f"Error during GAR bulk upload: {e}")


@shared_task(queue="upload")
def gld_bulk_upload_task(
    bulk_upload_instance_uuid: str,
    measurement_tvp_file_uuid: str,
) -> None:
    """Celery task that handles the bulk upload for GAR data after a POST on the bulkupload endpoint."""
    try:
        uploader = GLDBulkUploader(
            bulk_upload_instance_uuid,
            measurement_tvp_file_uuid,
        )
        uploader.process()
    except Exception as e:
        logger.info(f"Error during GLD bulk upload: {e}")


@shared_task(queue="upload")
def gmn_bulk_upload_task(
    bulk_upload_instance_uuid: str,
    file_uuid: str,
) -> None:
    """Celery task that handles the bulk upload for GAR data after a POST on the bulkupload endpoint."""
    try:
        uploader = GMNBulkUploader(
            bulk_upload_instance_uuid,
            file_uuid,
        )
        uploader.process()
    except Exception as e:
        logger.info(f"Error during GMN bulk upload: {e}")


# ---------------------------------------------------------------------------
# Async bulk import – durable per-BRO-ID work items
# ---------------------------------------------------------------------------

STALE_IMPORT_ITEM_AFTER = timedelta(hours=1)
IMPORT_RECOVERY_INTERVAL_SECONDS = 6 * 60 * 60
IMPORT_ITEM_HEARTBEAT_SECONDS = 5 * 60


def _import_lock_key(import_task: api_models.ImportTask) -> dict[str, str]:
    return {
        "kvk_number": import_task.kvk_number or "",
        "bro_domain": import_task.bro_domain,
    }


def _acquire_import_task_lock(import_task_uuid: str) -> bool:
    with transaction.atomic():
        import_task = api_models.ImportTask.objects.select_for_update().get(
            uuid=import_task_uuid
        )
        if import_task.status in ("COMPLETED", "FAILED"):
            return False

        lock, _ = api_models.ImportTaskDomainLock.objects.get_or_create(
            **_import_lock_key(import_task)
        )
        lock = api_models.ImportTaskDomainLock.objects.select_for_update().get(
            pk=lock.pk
        )
        active_task = lock.active_import_task
        if (
            active_task
            and active_task.uuid != import_task.uuid
            and active_task.status in ("PENDING", "PROCESSING")
        ):
            return False

        lock.active_import_task = import_task
        lock.save(update_fields=["active_import_task"])
        if import_task.status != "PROCESSING":
            import_task.status = "PROCESSING"
            import_task.progress = 0.0
            import_task.log = "Fetching BRO IDs..."
            import_task.save(update_fields=["status", "progress", "log"])
    return True


def _release_import_task_lock(import_task_uuid: str) -> None:
    import_task = api_models.ImportTask.objects.get(uuid=import_task_uuid)
    next_task_uuid = None
    with transaction.atomic():
        lock = (
            api_models.ImportTaskDomainLock.objects.select_for_update()
            .filter(
                active_import_task_id=import_task.uuid,
                **_import_lock_key(import_task),
            )
            .first()
        )
        if lock is None:
            return

        next_task = (
            api_models.ImportTask.objects.filter(
                status="PENDING", **_import_lock_key(import_task)
            )
            .exclude(uuid=import_task.uuid)
            .order_by("created")
            .first()
        )
        lock.active_import_task = next_task
        lock.save(update_fields=["active_import_task"])
        if next_task:
            next_task_uuid = str(next_task.uuid)

    if next_task_uuid:
        fetch_bro_ids_and_dispatch_task.delay(next_task_uuid)


def _dispatch_pending_import_items(import_task_uuid: str) -> None:
    now = timezone.now()
    item_uuids = (
        api_models.ImportTaskItem.objects.filter(
            import_task_id=import_task_uuid,
            import_task__status="PROCESSING",
            status="PENDING",
        )
        .filter(Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now))
        .values_list("uuid", flat=True)
    )
    for item_uuid in item_uuids.iterator():
        import_task_item_task.delay(str(item_uuid))


@shared_task(queue="default")
def fetch_bro_ids_and_dispatch_task(import_task_instance_uuid: str) -> None:
    """Fetch BRO IDs, persist them, then queue one durable task per ID."""
    if not _acquire_import_task_lock(import_task_instance_uuid):
        return

    import_task = api_models.ImportTask.objects.get(uuid=import_task_instance_uuid)
    if import_task.items.exists():
        _dispatch_pending_import_items(import_task_instance_uuid)
        return

    try:
        importer = bulk_import.BulkImporter(import_task_instance_uuid)
        url = importer._create_bro_ids_import_url()
        bro_ids = importer._fetch_bro_ids(url)
    except Exception as e:
        import_task.status = "FAILED"
        import_task.log = f"Failed to fetch BRO IDs: {e}"
        import_task.save(update_fields=["status", "log"])
        logger.exception("fetch_bro_ids_and_dispatch_task failed")
        _release_import_task_lock(import_task_instance_uuid)
        return

    if not bro_ids:
        import_task.status = "COMPLETED"
        import_task.progress = 100.0
        import_task.log = "No BRO IDs found – nothing to import."
        import_task.save(update_fields=["status", "progress", "log"])
        _release_import_task_lock(import_task_instance_uuid)
        return

    api_models.ImportTaskItem.objects.bulk_create(
        [
            api_models.ImportTaskItem(
                import_task_id=import_task_instance_uuid,
                bro_id=bro_id,
                log="Queued",
            )
            for bro_id in bro_ids
        ],
        ignore_conflicts=True,
    )
    import_task.log = f"Dispatching {len(bro_ids)} import tasks..."
    import_task.save(update_fields=["log"])
    _dispatch_pending_import_items(import_task_instance_uuid)


def _claim_import_task_item(
    item_uuid: str, celery_task_id: str
) -> tuple[api_models.ImportTaskItem | None, float | None]:
    now = timezone.now()
    with transaction.atomic():
        item = (
            api_models.ImportTaskItem.objects.select_for_update()
            .select_related("import_task")
            .get(uuid=item_uuid)
        )
        if item.status in ("COMPLETED", "FAILED", "PROCESSING"):
            return None, None
        if item.import_task.status != "PROCESSING":
            return None, None

        due_at = item.next_attempt_at
        cooldown = api_models.ImportDomainCooldown.objects.filter(
            bro_domain=item.import_task.bro_domain
        ).first()
        if cooldown and cooldown.retry_after_until:
            if due_at is None or cooldown.retry_after_until > due_at:
                due_at = cooldown.retry_after_until

        if due_at and due_at > now:
            item.next_attempt_at = due_at
            item.log = f"Retry scheduled for {due_at.isoformat()}"
            item.save(update_fields=["next_attempt_at", "log", "updated"])
            return None, (due_at - now).total_seconds()

        item.status = "PROCESSING"
        item.processing_task_id = celery_task_id
        item.next_attempt_at = None
        item.attempt_count += 1
        item.log = f"Import attempt {item.attempt_count} started"
        item.save(
            update_fields=[
                "status",
                "processing_task_id",
                "next_attempt_at",
                "attempt_count",
                "log",
                "updated",
            ]
        )
    return item, None


def _heartbeat_import_task_item(
    item_uuid: str, celery_task_id: str, stop_event: Event
) -> None:
    while not stop_event.wait(IMPORT_ITEM_HEARTBEAT_SECONDS):
        close_old_connections()
        try:
            api_models.ImportTaskItem.objects.filter(
                uuid=item_uuid,
                status="PROCESSING",
                processing_task_id=celery_task_id,
            ).update(updated=timezone.now())
        finally:
            close_old_connections()


def _finish_import_task_item(
    item_uuid: str, celery_task_id: str, status: str, message: str
) -> bool:
    updated = api_models.ImportTaskItem.objects.filter(
        uuid=item_uuid,
        status="PROCESSING",
        processing_task_id=celery_task_id,
    ).update(
        status=status,
        processing_task_id=None,
        next_attempt_at=None,
        log=message,
        updated=timezone.now(),
    )
    if updated:
        _refresh_import_task_status(
            str(
                api_models.ImportTaskItem.objects.values_list(
                    "import_task_id", flat=True
                ).get(uuid=item_uuid)
            )
        )
    return bool(updated)


def _refresh_import_task_status(import_task_uuid: str) -> None:
    should_release_lock = False
    with transaction.atomic():
        import_task = api_models.ImportTask.objects.select_for_update().get(
            uuid=import_task_uuid
        )
        total = import_task.items.count()
        if total == 0:
            return

        succeeded = import_task.items.filter(status="COMPLETED").count()
        failed = import_task.items.filter(status="FAILED").count()
        terminal = succeeded + failed
        import_task.progress = succeeded * 100.0 / total
        if terminal == total:
            import_task.status = "COMPLETED" if succeeded else "FAILED"
            import_task.progress = 100.0
            failed_ids = list(
                import_task.items.filter(status="FAILED").values_list(
                    "bro_id", flat=True
                )[:20]
            )
            summary = f"Import voltooid: {succeeded} geslaagd, {failed} mislukt."
            if failed_ids:
                summary += f" Mislukte IDs: {', '.join(failed_ids)}"
                if failed > len(failed_ids):
                    summary += f" … en {failed - len(failed_ids)} meer."
            import_task.log = summary
            should_release_lock = True
        else:
            import_task.status = "PROCESSING"
            import_task.log = (
                f"Import in uitvoering: {terminal}/{total} BRO-ID's afgerond."
            )
        import_task.save(update_fields=["status", "progress", "log", "updated"])

    if should_release_lock:
        _release_import_task_lock(import_task_uuid)


def _retry_after_seconds(response) -> float:
    retry_after = response.headers.get("Retry-After") if response is not None else None
    if retry_after:
        try:
            return max(0.0, float(retry_after))
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(retry_after)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=UTC)
                return max(0.0, (retry_at - timezone.now()).total_seconds())
            except (TypeError, ValueError, OverflowError):
                pass
    return 5.0 + random.uniform(0.0, 2.5)


def _defer_rate_limited_import_item(
    item_uuid: str, celery_task_id: str, error: HTTPError
) -> None:
    item = api_models.ImportTaskItem.objects.select_related("import_task").get(
        uuid=item_uuid
    )
    now = timezone.now()
    delay = _retry_after_seconds(error.response)
    proposed_retry_at = now + timedelta(seconds=delay)

    with transaction.atomic():
        cooldown, _ = api_models.ImportDomainCooldown.objects.get_or_create(
            bro_domain=item.import_task.bro_domain
        )
        cooldown = api_models.ImportDomainCooldown.objects.select_for_update().get(
            bro_domain=item.import_task.bro_domain
        )
        retry_at = proposed_retry_at
        if cooldown.retry_after_until and cooldown.retry_after_until > retry_at:
            retry_at = cooldown.retry_after_until
        cooldown.retry_after_until = retry_at
        cooldown.save(update_fields=["retry_after_until", "updated"])

        api_models.ImportTaskItem.objects.filter(
            uuid=item_uuid,
            status="PROCESSING",
            processing_task_id=celery_task_id,
        ).update(
            status="PENDING",
            force_import=True,
            processing_task_id=None,
            next_attempt_at=retry_at,
            log=f"Rate limited; retry scheduled for {retry_at.isoformat()}",
            updated=timezone.now(),
        )

    delay = max(0.0, (retry_at - timezone.now()).total_seconds())
    import_task_item_task.apply_async(args=[str(item_uuid)], countdown=delay)
    logger.info(
        "BRO domain %s rate-limited; deferred %s for %.1f seconds",
        item.import_task.bro_domain,
        item.bro_id,
        delay,
    )


@shared_task(bind=True, queue="default", ignore_result=True)
def import_task_item_task(self, item_uuid: str) -> dict:
    """Import one durable BRO-ID work item, deferring rate limits without blocking."""
    celery_task_id = self.request.id or str(uuid4())
    item, delay = _claim_import_task_item(item_uuid, celery_task_id)
    if delay is not None:
        import_task_item_task.apply_async(args=[str(item_uuid)], countdown=delay)
        return {"status": "deferred"}
    if item is None:
        return {"status": "already claimed or complete"}

    stop_event = Event()
    heartbeat = Thread(
        target=_heartbeat_import_task_item,
        args=(str(item.uuid), celery_task_id, stop_event),
        daemon=True,
    )
    heartbeat.start()

    try:
        importer_class = config.object_importer_mapping.get(item.import_task.bro_domain)
        if importer_class is None:
            raise ValueError(f"Unknown domain: {item.import_task.bro_domain}")
        data_owner = item.import_task.data_owner
        if data_owner is None:
            raise ValueError("ImportTask has no data owner")
        importer = importer_class(item.bro_id, data_owner)
        importer.defer_rate_limits = True
        importer.run(force=item.force_import)
    except HTTPError as error:
        response = error.response
        if response is not None and response.status_code == 429:
            _defer_rate_limited_import_item(str(item.uuid), celery_task_id, error)
            return {"status": "rate limited", "bro_id": item.bro_id}
        _finish_import_task_item(str(item.uuid), celery_task_id, "FAILED", str(error))
        logger.info("Error importing %s: %s", item.bro_id, error)
        return {"status": "failed", "bro_id": item.bro_id}
    except Exception as error:
        _finish_import_task_item(str(item.uuid), celery_task_id, "FAILED", str(error))
        logger.exception("Error importing %s", item.bro_id)
        return {"status": "failed", "bro_id": item.bro_id}
    else:
        _finish_import_task_item(
            str(item.uuid), celery_task_id, "COMPLETED", "Import completed"
        )
        logger.info("Imported %s successfully.", item.bro_id)
        return {"status": "completed", "bro_id": item.bro_id}
    finally:
        stop_event.set()
        heartbeat.join(timeout=1)


@shared_task(queue="default")
def recover_bulk_import_tasks() -> dict[str, int]:
    """Recover pending work and BRO-ID imports whose heartbeat is stale."""
    now = timezone.now()
    stale_before = now - STALE_IMPORT_ITEM_AFTER
    stale_item_uuids = list(
        api_models.ImportTaskItem.objects.filter(
            status="PROCESSING", updated__lt=stale_before
        ).values_list("uuid", flat=True)
    )
    recovered_items = 0
    for item_uuid in stale_item_uuids:
        with transaction.atomic():
            item = api_models.ImportTaskItem.objects.select_for_update().get(
                uuid=item_uuid
            )
            if item.status != "PROCESSING" or item.updated >= stale_before:
                continue
            item.status = "PENDING"
            item.force_import = True
            item.processing_task_id = None
            item.next_attempt_at = None
            item.log = "Recovered after stale processing"
            item.save(
                update_fields=[
                    "status",
                    "force_import",
                    "processing_task_id",
                    "next_attempt_at",
                    "log",
                    "updated",
                ]
            )
            recovered_items += 1

    processing_parent_ids = list(
        api_models.ImportTask.objects.filter(status="PROCESSING", items__isnull=False)
        .distinct()
        .values_list("uuid", flat=True)
    )
    for import_task_uuid in processing_parent_ids:
        _refresh_import_task_status(str(import_task_uuid))

    pending_parent_ids = list(
        api_models.ImportTask.objects.filter(status="PENDING").values_list(
            "uuid", flat=True
        )
    )
    stale_fetch_ids = list(
        api_models.ImportTask.objects.filter(
            status="PROCESSING",
            updated__lt=stale_before,
            items__isnull=True,
        )
        .distinct()
        .values_list("uuid", flat=True)
    )
    for import_task_uuid in pending_parent_ids + stale_fetch_ids:
        fetch_bro_ids_and_dispatch_task.delay(str(import_task_uuid))

    pending_item_ids = list(
        api_models.ImportTaskItem.objects.filter(
            status="PENDING", import_task__status="PROCESSING"
        )
        .filter(Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now))
        .values_list("uuid", flat=True)
    )
    for item_uuid in pending_item_ids:
        import_task_item_task.delay(str(item_uuid))

    return {
        "recovered_stale_items": recovered_items,
        "dispatched_pending_items": len(pending_item_ids),
        "dispatched_pending_imports": len(pending_parent_ids) + len(stale_fetch_ids),
    }


def _run_single_object_import(
    bro_id: str,
    bro_domain: str,
    data_owner_id: str,
    import_task_instance_uuid: str,
    force: bool,
    total: int,
) -> dict:
    """Shared implementation for both object import tasks."""
    from api.models import ImportTask, Organisation

    try:
        importer_class = config.object_importer_mapping.get(bro_domain)
        if importer_class is None:
            return {
                "bro_id": bro_id,
                "success": False,
                "error": f"Unknown domain: {bro_domain}",
            }

        data_owner = Organisation.objects.get(uuid=data_owner_id)
        importer = importer_class(bro_id, data_owner)
        importer.defer_rate_limits = True
        importer.run(force=force)

        # Atomically increment progress so concurrent tasks don't overwrite each other
        increment = 100.0 / total
        ImportTask.objects.filter(uuid=import_task_instance_uuid).update(
            progress=F("progress") + increment
        )

        logger.info(f"Imported {bro_id} successfully.")
        return {"bro_id": bro_id, "success": True}

    except Exception as e:
        logger.info(f"Error importing {bro_id}: {e}")
        return {"bro_id": bro_id, "success": False, "error": str(e)}


@shared_task(queue="default", rate_limit="20/m")
def import_single_object_task(
    bro_id: str,
    bro_domain: str,
    data_owner_id: str,
    import_task_instance_uuid: str,
    force: bool,
    total: int,
) -> dict:
    """Import a single non-GLD BRO object and return a result dict.

    This task is designed to never raise so that the chord callback always
    fires, even when individual objects fail.

    Rate-limited to 20/min per worker to stay within BRO API tolerances.
    Increment is calculated per-task so progress stays accurate regardless of
    task ordering.
    """
    return _run_single_object_import(
        bro_id, bro_domain, data_owner_id, import_task_instance_uuid, force, total
    )


@shared_task(queue="gld_import", rate_limit="3/m")
def import_single_gld_object_task(
    bro_id: str,
    bro_domain: str,
    data_owner_id: str,
    import_task_instance_uuid: str,
    force: bool,
    total: int,
) -> dict:
    """Import a single GLD object and return a result dict.

    GLD imports make many sub-requests per object (one observation summary +
    one request per observation), so they are rate-limited more aggressively
    than other domains to avoid hitting the BRO API rate limit when multiple
    GLD imports run in parallel.

    Run workers for this queue with low concurrency, e.g.:
        celery -A brostar_api worker -Q gld_import --concurrency=1
    """
    return _run_single_object_import(
        bro_id, bro_domain, data_owner_id, import_task_instance_uuid, force, total
    )


@shared_task(queue="default")
def finalize_bulk_import_task(
    results: list[dict], import_task_instance_uuid: str
) -> None:
    """Chord callback: summarise results and mark ImportTask as COMPLETED or FAILED."""
    import_task = api_models.ImportTask.objects.get(uuid=import_task_instance_uuid)

    successes = sum(1 for r in results if r and r.get("success"))
    failures = len(results) - successes
    failed_ids = [r["bro_id"] for r in results if r and not r.get("success")]

    if successes == 0 and failures > 0:
        import_task.status = "FAILED"
    else:
        import_task.status = "COMPLETED"

    import_task.progress = 100.0
    summary = f"Import voltooid: {successes} geslaagd, {failures} mislukt."
    if failed_ids:
        summary += f" Mislukte IDs: {', '.join(failed_ids[:20])}"
        if len(failed_ids) > 20:
            summary += f" … en {len(failed_ids) - 20} meer."
    import_task.log = summary
    import_task.save(update_fields=["status", "progress", "log"])
    logger.info(f"finalize_bulk_import_task: {summary}")
    _release_import_task_lock(import_task_instance_uuid)


# ---------------------------------------------------------------------------
# Individual object import
# ---------------------------------------------------------------------------


@shared_task(queue="default")
def import_object_task(object_import_task_uuid: str) -> None:
    """Import a single BRO object tracked by an ObjectImportTask instance.

    Triggered by ``ObjectImportTaskViewSet.create()``.  Updates
    ``ObjectImportTask.status`` and ``ObjectImportTask.log`` on completion.
    """
    obj_task = api_models.ObjectImportTask.objects.get(uuid=object_import_task_uuid)
    obj_task.status = "PROCESSING"
    obj_task.save(update_fields=["status"])

    try:
        importer_class = config.object_importer_mapping.get(obj_task.bro_domain)
        if importer_class is None:
            raise ValueError(
                f"No importer available for domain '{obj_task.bro_domain}'."
            )

        importer = importer_class(obj_task.bro_id, obj_task.data_owner)
        importer.run(force=obj_task.force)

        obj_task.status = "COMPLETED"
        obj_task.log = f"Import van {obj_task.bro_id} geslaagd."
        logger.info(f"import_object_task: {obj_task.bro_id} completed.")

    except Exception as e:
        obj_task.status = "FAILED"
        obj_task.log = str(e)
        logger.info(f"import_object_task: {obj_task.bro_id} failed – {e}")

    obj_task.save(update_fields=["status", "log"])
