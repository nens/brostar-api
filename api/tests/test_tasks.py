from unittest import mock

import pytest
from celery.exceptions import Retry

from api.tasks import (
    check_delivery_status_task,
    cleanup_upload_tasks,
    deliver_xml_file_task,
    validate_xml_file_task,
)


def test_cleanup_upload_tasks_invokes_management_command(mocker):
    call_command = mocker.patch("api.tasks.call_command")

    cleanup_upload_tasks()

    call_command.assert_called_once_with("uploadtasks_cleanup")


@mock.patch("api.tasks.api_models.UploadTask.objects.get")
@mock.patch("api.tasks.utils.validate_xml_file")
@mock.patch("api.bro_upload.object_upload.XMLGenerator.create_xml_file")
def test_validate_xml_file_task_valid(mock_create, mock_validate, mock_get):
    mock_instance = mock.Mock()
    mock_instance.data_owner.bro_user_token = "user"
    mock_instance.data_owner.bro_user_password = "pass"
    mock_get.return_value = mock_instance

    mock_validate.return_value = {"status": "VALIDE"}
    mock_create.return_value = "<xml>data</xml>"

    _ = validate_xml_file_task("uuid")

    mock_validate.assert_called_once_with(
        "<xml>data</xml>",
        "user",
        "pass",
        mock_instance.project_number,
    )
    assert mock_instance.save.called


def test_validate_xml_file_task_logs_invalid_bro_credentials_in_upload_task():
    credential_error = (
        "Ingestelde gebruikers en wachtwoord tokens kloppen niet volgens de BRO."
    )
    mock_instance = mock.Mock()

    with (
        mock.patch(
            "api.tasks.api_models.UploadTask.objects.get",
            return_value=mock_instance,
        ),
        mock.patch(
            "api.tasks.utils.validate_xml_file",
            return_value={"status": "NIET-VALIDE", "errors": [credential_error]},
        ),
        mock.patch(
            "api.bro_upload.object_upload.XMLGenerator.create_xml_file",
            return_value="<xml>data</xml>",
        ),
    ):
        result = validate_xml_file_task("uuid")

    assert result is None
    assert mock_instance.status == "FAILED"
    assert mock_instance.log == credential_error
    assert mock_instance.bro_errors == [credential_error]


@mock.patch("api.tasks.api_models.UploadTask.objects.get")
@mock.patch("api.tasks.utils.create_upload_url")
@mock.patch("api.tasks.utils.add_xml_to_upload")
@mock.patch("api.tasks.utils.create_delivery")
@mock.patch("api.bro_upload.object_upload.XMLGenerator.create_xml_file")
def test_deliver_xml_file_task(
    mock_create_xml,
    mock_create_delivery,
    mock_add_xml,
    mock_create_upload_url,
    mock_get,
):
    mock_instance = mock.Mock()
    mock_get.return_value = mock_instance
    mock_create_xml.return_value = "<xml>data</xml>"
    mock_create_upload_url.return_value = {
        "status": "OK",
        "upload_url": "http://publieke.broservices/api/v1/1234/uploads/12345",
    }
    mock_response = mock.Mock()
    mock_response.headers = {
        "Location": "https://www.bronhouderportaal-bro.nl/api/v2/1234/uploads/"
    }
    mock_response.raise_for_status = mock.Mock()
    mock_add_xml.return_value = (mock_response, None)
    mock_create_delivery.return_value = "delivery_url"

    context = {
        "upload_task_instance_uuid": "uuid",
        "xml_file": "<xml>",
        "bro_username": "user",
        "bro_password": "pass",
    }
    result = deliver_xml_file_task(context)

    assert result["delivery_url"] == "delivery_url"
    assert mock_instance.save.called


@mock.patch("api.tasks.api_models.UploadTask.objects.get")
@mock.patch("api.tasks.utils.create_upload_url")
@mock.patch("api.tasks.utils.add_xml_to_upload")
@mock.patch("api.bro_upload.object_upload.XMLGenerator.create_xml_file")
def test_deliver_xml_file_task_retries_duplicate_with_updated_metadata(
    mock_create_xml,
    mock_add_xml,
    mock_create_upload_url,
    mock_get,
):
    mock_instance = mock.Mock()
    mock_instance.metadata = {}
    mock_get.return_value = mock_instance
    mock_create_xml.return_value = "<xml>data</xml>"
    mock_create_upload_url.return_value = {
        "status": "OK",
        "upload_url": "http://publieke.broservices/api/v1/1234/uploads/12345",
    }
    detail = "Bestand request.xml is al eerder geleverd in leveringen: [6689654]."
    mock_add_xml.return_value = (None, detail)

    result = deliver_xml_file_task({"upload_task_instance_uuid": "uuid"})

    assert result is None
    assert mock_instance.metadata["_delivery_filename_suffix"] == 1
    assert mock_instance.status == "PENDING"
    mock_instance.save.assert_called_once_with(
        update_fields=["metadata", "status", "log"]
    )
    mock_add_xml.assert_called_once_with(
        "<xml>data</xml>",
        "http://publieke.broservices/api/v1/1234/uploads/12345",
        mock_instance.data_owner.bro_user_token,
        mock_instance.data_owner.bro_user_password,
        filename_suffix=0,
    )


@mock.patch("api.tasks.api_models.UploadTask.objects.get")
@mock.patch("api.tasks.utils.create_upload_url")
@mock.patch("api.tasks.utils.add_xml_to_upload")
@mock.patch("api.bro_upload.object_upload.XMLGenerator.create_xml_file")
def test_deliver_xml_file_task_logs_bro_error_detail(
    mock_create_xml,
    mock_add_xml,
    mock_create_upload_url,
    mock_get,
):
    mock_instance = mock.Mock()
    mock_get.return_value = mock_instance
    mock_create_xml.return_value = "<xml>data</xml>"
    mock_create_upload_url.return_value = {
        "status": "OK",
        "upload_url": "http://publieke.broservices/api/v1/1234/uploads/12345",
    }
    detail = "BRO rejected the upload because the XML is invalid."
    mock_add_xml.return_value = (None, detail)

    result = deliver_xml_file_task(
        {
            "upload_task_instance_uuid": "uuid",
            "xml_file": "<xml>",
            "bro_username": "user",
            "bro_password": "pass",
        }
    )

    assert result is None
    assert mock_instance.status == "FAILED"
    assert mock_instance.log == (
        f"Het XML-bestand kon niet aan de levering worden toegevoegd. Reden: {detail}"
    )


@mock.patch("api.tasks.utils.check_delivery_status")
@mock.patch("api.tasks.api_models.UploadTask.objects.get")
def test_check_delivery_status_task_delivered(mock_get, mock_check_status):
    # Arrange
    mock_instance = mock.Mock()
    mock_organisation = mock.Mock()
    mock_instance.data_owner = mock_organisation
    mock_instance.data_owner.request_count = 5  # initial count
    mock_get.return_value = mock_instance

    # Mock successful BRO delivery response
    mock_check_status.return_value = {
        "status": "DOORGELEVERD",
        "brondocuments": [
            {"status": "OPGENOMEN_LVBRO", "broId": "GMW00000083478", "errors": []}
        ],
    }

    context = {
        "upload_task_instance_uuid": "uuid",
        "delivery_url": "url",
        "bro_username": "u",
        "bro_password": "p",
    }

    # Act
    result = check_delivery_status_task(context)

    # Assert
    # Upload task instance updated correctly
    assert mock_instance.status == "COMPLETED"
    assert mock_instance.bro_id == "GMW00000083478"
    assert mock_instance.progress == 100.0
    assert "Upload geslaagd" in mock_instance.log
    mock_instance.save.assert_any_call(
        update_fields=["progress", "log", "bro_id", "status"]
    )

    # Organisation request counter incremented and saved
    assert mock_organisation.request_count == 6
    mock_organisation.save.assert_called_once_with(update_fields=["request_count"])

    # Function returns the same context on success
    assert result == context


@mock.patch("api.tasks.check_delivery_status_task.retry")
@mock.patch("api.tasks.utils.check_delivery_status", return_value=None)
@mock.patch("api.tasks.api_models.UploadTask.objects.get")
def test_check_delivery_status_task_retries_when_delivery_info_missing(
    mock_get, mock_check_status, mock_retry
):
    mock_instance = mock.Mock()
    mock_get.return_value = mock_instance
    mock_retry.side_effect = Retry()

    context = {
        "upload_task_instance_uuid": "uuid",
        "delivery_url": "url",
    }

    with pytest.raises(Retry):
        check_delivery_status_task.run(context)

    mock_check_status.assert_called_once()
    mock_retry.assert_called_once()
    assert mock_retry.call_args.kwargs["countdown"] == 5
    assert "Delivery not ready" in str(mock_retry.call_args.kwargs["exc"])
    assert "geen informatie" in mock_instance.log


# @mock.patch("api.tasks.api_models.UploadTask.objects.get")
# @mock.patch("api.tasks.utils.check_delivery_status")
# def test_check_delivery_status_task_retries(mock_check_status, mock_get):
#     mock_instance = mock.Mock()
#     mock_get.return_value = mock_instance

#     # Simulate delivery status not completed (no errors)
#     mock_check_status.return_value = {
#         "status": "PROCESSING",
#         "brondocuments": [{"status": "PROCESSING", "errors": []}],
#     }

#     # Patch self.retry to simulate 4 retries, then succeed
#     retry_call_count = 0

#     def fake_retry(*args, **kwargs):
#         nonlocal retry_call_count
#         retry_call_count += 1
#         # Simulate MaxRetriesExceededError on 4th retry
#         if retry_call_count >= 4:
#             return
#         raise DeliveryNotReadyError  # Will normally retry

#     # Patch the retry method of the task
#     with mock.patch.object(check_delivery_status_task, "retry", side_effect=fake_retry):
#         context = {
#             "upload_task_instance_uuid": "uuid",
#             "delivery_url": "url",
#             "bro_username": "u",
#             "bro_password": "p",
#         }

#         # Run the task; it should go through 4 retries
#         check_delivery_status_task(context)

#     # Check that retry was called 4 times
#     assert retry_call_count == 4

#     # Check that the task was marked UNFINISHED after exceeding retries
#     assert mock_instance.status == "UNFINISHED"
#     assert mock_instance.progress == 95.0
#     assert mock_instance.save.called
