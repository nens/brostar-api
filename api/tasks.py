import logging
import random
from bisect import bisect_left, bisect_right
from datetime import UTC, timedelta
from email.utils import parsedate_to_datetime
from logging import getLogger

from celery import chain, shared_task
from celery.exceptions import MaxRetriesExceededError
from django.core.management import call_command
from django.db.models import Q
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
from api.corrections.exceptions import BROUnavailable, ObjectNotFound
from api.utils.close_related_objects import add_to_log, close_related_objects

logger = logging.getLogger("general")


logger = getLogger(__name__)

DUPLICATE_DELIVERY_FILENAME_SUFFIX = "_delivery_filename_suffix"


@shared_task(queue="default", ignore_result=True)
def cleanup_upload_tasks() -> None:
    call_command("uploadtasks_cleanup")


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
# Async bulk import – one sequential import chain per ImportTask
# ---------------------------------------------------------------------------

STALE_IMPORT_AFTER = timedelta(minutes=30)
IMPORT_WINDOW_SIZE = 50
IMPORT_RATE_LIMIT_MAX_RETRIES = 10
IMPORT_MAX_LOGGED_FAILURES = 20
IMPORT_FAILURE_PREFIX = "Mislukt: "


@shared_task(queue="default")
def fetch_bro_ids_and_dispatch_task(import_task_instance_uuid: str) -> None:
    """Start an ImportTask's import chain, or resume it at its current ID."""
    import_task = api_models.ImportTask.objects.filter(
        uuid=import_task_instance_uuid
    ).first()
    if import_task is None:
        return

    force = import_task.log == "FORCE"
    started = api_models.ImportTask.objects.filter(
        uuid=import_task_instance_uuid, status="PENDING"
    ).update(
        status="PROCESSING",
        progress=import_task.progress or 0.0,
        log=_build_import_log(import_task.log, "BRO-ID's ophalen..."),
        updated=timezone.now(),
    )
    if not started:
        return

    def fail(message: str) -> None:
        api_models.ImportTask.objects.filter(uuid=import_task_instance_uuid).update(
            status="FAILED", log=message, updated=timezone.now()
        )

    if import_task.bro_domain not in config.object_importer_mapping:
        fail("The import for this BRO domain is not available yet.")
        return

    try:
        bro_ids = bulk_import.fetch_sorted_bro_ids(
            import_task.bro_domain, import_task.kvk_number
        )
    except Exception as e:
        logger.exception("fetch_bro_ids_and_dispatch_task failed")
        fail(f"Failed to fetch BRO IDs: {e}")
        return

    if not bro_ids:
        api_models.ImportTask.objects.filter(uuid=import_task_instance_uuid).update(
            status="COMPLETED",
            progress=100.0,
            log="No BRO IDs found – nothing to import.",
            updated=timezone.now(),
        )
        return

    current_id = import_task.current_id
    start = bisect_left(bro_ids, current_id) if current_id else 0
    if start >= len(bro_ids):
        _complete_import_task(import_task_instance_uuid, len(bro_ids))
        return

    _dispatch_import_window(
        import_task_instance_uuid,
        bro_ids,
        start,
        expected_id=current_id,
        force=force,
        resumed=bool(current_id),
    )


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


def _build_import_log(
    previous_log: str | None, status_line: str, failure: str = ""
) -> str:
    """Compose the ImportTask log: a status line plus the most recent failures."""
    failures = [
        line
        for line in (previous_log or "").splitlines()
        if line.startswith(IMPORT_FAILURE_PREFIX)
    ]
    if failure:
        failures.append(f"{IMPORT_FAILURE_PREFIX}{failure}")
    return "\n".join([status_line, *failures[-IMPORT_MAX_LOGGED_FAILURES:]])


def _complete_import_task(import_task_uuid: str, total: int) -> None:
    import_task = api_models.ImportTask.objects.get(uuid=import_task_uuid)
    api_models.ImportTask.objects.filter(
        uuid=import_task_uuid, status="PROCESSING"
    ).update(
        status="COMPLETED",
        progress=100.0,
        log=_build_import_log(
            import_task.log, f"Import voltooid: {total} BRO-ID's verwerkt."
        ),
        updated=timezone.now(),
    )
    logger.info("Completed import %s.", import_task_uuid)


def _dispatch_import_window(
    import_task_uuid: str,
    bro_ids: list[str],
    start: int,
    expected_id: str | None,
    force: bool,
    resumed: bool = False,
) -> None:
    """Queue the next window of BRO-IDs as one sequential chain.

    The chain ends with a task that fetches the following window, so a chain
    message never carries more than IMPORT_WINDOW_SIZE steps.
    """
    window = bro_ids[start : start + IMPORT_WINDOW_SIZE]
    previous_id = expected_id
    steps = []
    for offset, bro_id in enumerate(window):
        steps.append(
            import_bro_id_task.si(
                import_task_uuid,
                bro_id,
                previous_id,
                start + offset,
                len(bro_ids),
                force or (resumed and offset == 0),
            )
        )
        previous_id = bro_id
    steps.append(continue_import_task.si(import_task_uuid, window[-1], force))
    chain(*steps).apply_async()


@shared_task(bind=True, queue="default", ignore_result=True)
def import_bro_id_task(
    self,
    import_task_uuid: str,
    bro_id: str,
    expected_id: str | None,
    index: int,
    total: int,
    force: bool = False,
) -> None:
    """Import one BRO-ID and make it the ImportTask's current ID.

    The current ID is only moved when it still equals ``expected_id``. A chain
    that lost that race is a duplicate and stops here. Failed imports are
    logged and skipped.
    """
    is_retry = self.request.retries > 0
    import_task = (
        api_models.ImportTask.objects.select_related("data_owner")
        .filter(uuid=import_task_uuid)
        .first()
    )
    claimable = Q(current_id=expected_id)
    if is_retry:
        claimable |= Q(current_id=bro_id)
    claimed = import_task is not None and api_models.ImportTask.objects.filter(
        claimable, uuid=import_task_uuid, status="PROCESSING"
    ).update(
        current_id=bro_id,
        log=_build_import_log(
            import_task.log, f"Bezig met {bro_id} ({index + 1}/{total})"
        ),
        updated=timezone.now(),
    )
    if not claimed:
        self.request.chain = None
        return

    failure = ""
    try:
        importer_class = config.object_importer_mapping.get(import_task.bro_domain)
        if importer_class is None or import_task.data_owner is None:
            raise ValueError("Unknown BRO domain or ImportTask without data owner")
        importer = importer_class(bro_id, import_task.data_owner)
        importer.defer_rate_limits = True
        importer.run(force=force or is_retry)
    except HTTPError as error:
        if error.response is not None and error.response.status_code == 429:
            try:
                raise self.retry(
                    countdown=_retry_after_seconds(error.response),
                    max_retries=IMPORT_RATE_LIMIT_MAX_RETRIES,
                )
            except MaxRetriesExceededError:
                failure = f"{bro_id}: rate limit bleef bestaan"
        else:
            failure = f"{bro_id}: {error}"
    except Exception as error:
        failure = f"{bro_id}: {error}"

    if failure:
        logger.info("Error importing %s: %s", bro_id, failure)
    else:
        logger.info("Imported %s successfully.", bro_id)

    current_log = (
        api_models.ImportTask.objects.filter(uuid=import_task_uuid, current_id=bro_id)
        .values_list("log", flat=True)
        .first()
    )
    if current_log is not None:
        api_models.ImportTask.objects.filter(
            uuid=import_task_uuid, current_id=bro_id
        ).update(
            progress=round((index + 1) * 100.0 / total, 2),
            log=_build_import_log(
                current_log, f"Laatst verwerkt: {bro_id} ({index + 1}/{total})", failure
            ),
            updated=timezone.now(),
        )


@shared_task(queue="default", ignore_result=True)
def continue_import_task(
    import_task_uuid: str, last_id: str, force: bool = False
) -> None:
    """Queue the window after ``last_id``, or complete the ImportTask."""
    import_task = api_models.ImportTask.objects.filter(
        uuid=import_task_uuid, status="PROCESSING", current_id=last_id
    ).first()
    if import_task is None:
        return

    try:
        bro_ids = bulk_import.fetch_sorted_bro_ids(
            import_task.bro_domain, import_task.kvk_number
        )
    except Exception as e:
        # Left PROCESSING: the recovery task resumes it once it is stale.
        logger.exception("Could not fetch BRO IDs to continue import")
        api_models.ImportTask.objects.filter(uuid=import_task_uuid).update(
            log=_build_import_log(
                import_task.log, f"BRO-ID's ophalen mislukt, wacht op herstel: {e}"
            )
        )
        return

    next_index = bisect_right(bro_ids, last_id)
    if next_index >= len(bro_ids):
        _complete_import_task(import_task_uuid, len(bro_ids))
        return
    _dispatch_import_window(import_task_uuid, bro_ids, next_index, last_id, force)


@shared_task(queue="default")
def recover_bulk_import_tasks() -> dict[str, int]:
    """Restart ImportTasks that never started or stopped making progress.

    A stalled ImportTask is reset to PENDING. Its import chain then resumes at
    the ImportTask's current ID.
    """
    stale_before = timezone.now() - STALE_IMPORT_AFTER
    stalled = api_models.ImportTask.objects.filter(
        status="PROCESSING", updated__lt=stale_before
    ).update(status="PENDING")

    pending_ids = list(
        api_models.ImportTask.objects.filter(status="PENDING").values_list(
            "uuid", flat=True
        )
    )
    for import_task_uuid in pending_ids:
        fetch_bro_ids_and_dispatch_task.delay(str(import_task_uuid))

    return {"stalled_imports": stalled, "dispatched_imports": len(pending_ids)}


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


@shared_task(bind=True, queue="default", max_retries=5)
def close_related_objects_task(self, removal_uuid: str) -> None:
    """Close what hangs on a removed well.

    A task of its own, because it asks the public BRO: when that fails, the
    removal itself stays COMPLETED. Tries again after 1, 2, 4, 8 and 16 minutes.
    """
    removal = api_models.UploadTask.objects.get(uuid=removal_uuid)
    try:
        close_related_objects(removal)
    except (BROUnavailable, ObjectNotFound) as error:
        if self.request.retries < self.max_retries:
            minutes = 2**self.request.retries  # 1, 2, 4, 8, 16
            raise self.retry(exc=error, countdown=minutes * 60)
        add_to_log(
            removal,
            "Gekoppelde registraties niet gesloten: de BRO gaf geen antwoord. "
            "Sluit ze zelf, of sla deze taak opnieuw op om het nog eens te proberen.",
        )
