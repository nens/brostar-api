from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from api import models as api_models
from api.tests import fixtures

user = fixtures.user
organisation = fixtures.organisation  # imported, even though not used in this file, because required for userprofile fixture
userprofile = fixtures.userprofile


@pytest.fixture
def api_client():
    return APIClient()


@pytest.mark.parametrize(
    ("measurement_count", "expected_status"),
    [(10_000, 201), (10_001, 400)],
)
@pytest.mark.django_db
def test_uploadtask_view_post_gld_addition_measurement_limit(
    api_client, user, userprofile, organisation, measurement_count, expected_status
):
    pair = {
        "censorReason": None,
        "censoringLimitvalue": None,
        "statusQualityControl": "onbeslist",
        "time": "2021-01-19T09:16:00+01:00",
        "value": -1.8,
    }
    data = {
        "bro_domain": "GLD",
        "project_number": "1",
        "registration_type": "GLD_Addition",
        "request_type": "registration",
        "metadata": {
            "requestReference": "test",
            "deliveryAccountableParty": "12345678",
            "qualityRegime": "IMBRO",
            "broId": "GLD00000001234",
        },
        "sourcedocument_data": {
            "beginPosition": "2021-01-19",
            "date": "2025-01-09",
            "endPosition": "2025-01-09",
            "investigatorKvk": "24483298",
            "observationType": "reguliereMeting",
            "processReference": "NPR_ISO.TR23211v2009",
            "evaluationProcedure": "oordeelDeskundig",
            "measurementInstrumentType": "drukSensor",
            "airPressureCompensationType": "None",
            "resultTime": "2025-01-09T09:52:00+01:00",
            "timeValuePairs": [pair.copy() for _ in range(measurement_count)],
            "validationStatus": "voorlopig",
        },
        "data_owner": organisation.uuid,
    }
    api_client.force_authenticate(user=user)
    existing_task_count = api_models.UploadTask.objects.count()

    response = api_client.post("/api/uploadtasks/", data, format="json")

    assert response.status_code == expected_status
    if measurement_count > 10_000:
        assert (
            response.data["detail"] == "Too many measurement provided, limit is 10 000."
        )
        assert api_models.UploadTask.objects.count() == existing_task_count
    else:
        assert api_models.UploadTask.objects.count() == existing_task_count + 1


@pytest.mark.django_db
def test_user_view_set_list(api_client, user):
    """Test the UserViewSet listview"""

    api_client.force_authenticate(user=user)
    url = reverse("api:user-list")
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_user_view_set_logged_in(api_client, user, userprofile):
    """Test the logged_in action of UserViewSet with a logged in user"""

    api_client.force_authenticate(user=user)

    url = reverse("api:user-logged-in")
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK

    expected_data = {
        "logged_in": True,
        "login_url": None,
        "logout_url": "http://testserver/api-auth/logout/",
        "user_id": user.pk,
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "organisation": userprofile.organisation.name,
        "organisation_url": f"http://testserver/api/organisations/{userprofile.organisation.uuid}",
        "kvk": userprofile.organisation.kvk_number,
        "organisation_current_request_count": 0,
        "bro_credentials_set": True,
    }
    assert response.data == expected_data


@pytest.mark.django_db
def test_user_view_set_not_logged_in(api_client):
    """Test the logged_in action of UserViewSet with no logged in user"""
    url = reverse("api:user-logged-in")
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_organisation_list_logged_in(api_client, user):
    """Test the organisation list endpoint"""
    api_client.force_authenticate(user=user)
    url = "/api/organisations/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_organisation_list_not_logged_in(
    api_client,
):
    """Test the organisation list endpoint"""
    url = "/api/organisations/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_importtask_view_set_list_not_logged_in(api_client):
    """Test the importtask list endpoint"""
    url = "/api/importtasks/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_importtask_view_set_list_logged_in(api_client, user, userprofile):
    """Test the importtask list endpoint
    Note: userprofile needs to be used as fixture for this test
    """
    api_client.force_authenticate(user=user)
    url = "/api/importtasks/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_importtask_view_post_valid_data(api_client, user, userprofile, organisation):
    """Test posting on the importtask enpoint
    Note: userprofile needs to be used as fixture for this test
    """
    api_client.force_authenticate(user=user)
    url = "/api/importtasks/"

    data = {
        "bro_domain": "GMN",
        "kvk_number": organisation.kvk_number,
        "data_owner": organisation.uuid,
    }

    response = api_client.post(url, data, format="json")

    assert response.status_code == status.HTTP_201_CREATED


@pytest.mark.django_db
def test_importtask_view_post_invalid_data(api_client, user, userprofile, organisation):
    """Test posting on the importtask enpoint
    Note: userprofile needs to be used as fixture for this test
    """
    api_client.force_authenticate(user=user)
    url = "/api/importtasks/"

    data = {
        "bro_domain": "non-existing",
        "kvk_number": organisation.kvk_number,
        "data_owner": organisation.uuid,
    }

    response = api_client.post(url, data, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_uploadtask_view_set_list_not_logged_in(api_client):
    """Test the uploadtask list endpoint"""
    url = "/api/uploadtasks/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_uploadtask_view_set_list_logged_in(api_client, user, userprofile):
    """Test the uploadtask list endpoint
    Note: userprofile needs to be used as fixture for this test
    """
    api_client.force_authenticate(user=user)
    url = "/api/uploadtasks/"
    response = api_client.get(url)

    assert response.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_uploadtask_view_post_valid_data(api_client, user, userprofile, organisation):
    """Test posting on the uploadtask enpoint
    Note: userprofile needs to be used as fixture for this test
    """
    api_client.force_authenticate(user=user)
    url = "/api/uploadtasks/"

    data = {
        "bro_domain": "GMN",
        "project_number": "1",
        "registration_type": "GMN_StartRegistration",
        "request_type": "registration",
        "metadata": {
            "requestReference": "test",
            "deliveryAccountableParty": "12345678",
            "qualityRegime": "IMBRO",
        },
        "sourcedocument_data": {
            "objectIdAccountableParty": "test",
            "name": "test",
            "deliveryContext": "kaderrichtlijnWater",
            "monitoringPurpose": "strategischBeheerKwaliteitRegionaal",
            "groundwaterAspect": "kwantiteit",
            "startDateMonitoring": "2024-01-01",
            "measuringPoints": [
                {
                    "measuringPointCode": "GMW000000038946",
                    "broId": "GMW000000038946",
                    "tubeNumber": "1",
                }
            ],
        },
        "data_owner": organisation.uuid,
    }

    response = api_client.post(url, data, format="json")

    assert response.status_code == status.HTTP_201_CREATED

    # Additional check to assert the returned data
    response_data = response.json()
    assert response_data["bro_domain"] == data["bro_domain"]
    assert response_data["project_number"] == data["project_number"]
    assert response_data["registration_type"] == data["registration_type"]
    assert response_data["request_type"] == data["request_type"]
    assert response_data["metadata"] == data["metadata"]
    assert response_data["sourcedocument_data"] == data["sourcedocument_data"]
    assert response_data["data_owner"] == str(organisation.uuid)


@pytest.mark.django_db
def test_uploadtask_view_post_whitespace_correction(
    api_client, user, userprofile, organisation
):
    """Test posting on the uploadtask enpoint
    Note: userprofile needs to be used as fixture for this test
    """
    api_client.force_authenticate(user=user)
    url = "/api/uploadtasks/"

    data = {
        "bro_domain": "GMN",
        "project_number": "1",
        "registration_type": "GMN_StartRegistration",
        "request_type": "registration",
        "metadata": {
            "requestReference": "test",
            "deliveryAccountableParty": "12345678",
            "qualityRegime": "IMBRO",
        },
        "sourcedocument_data": {
            "objectIdAccountableParty": "test",
            "name": "test",
            "deliveryContext": " kaderrichtlijnWater",
            "monitoringPurpose": "strategischBeheerKwaliteitRegionaal",
            "groundwaterAspect": "kwantiteit ",
            "startDateMonitoring": "2024-01-01",
            "measuringPoints": [
                {
                    "measuringPointCode": "GMW000000038946 ",
                    "broId": "GMW000000038946",
                    "tubeNumber": "1",
                }
            ],
        },
        "data_owner": organisation.uuid,
    }

    response = api_client.post(url, data, format="json")

    assert response.status_code == status.HTTP_201_CREATED

    # Additional check to assert the returned data
    response_data = response.json()

    # Check if whitespace is stripped in the returned data
    assert (
        response_data["sourcedocument_data"]["deliveryContext"] == "kaderrichtlijnWater"
    )
    assert response_data["sourcedocument_data"]["groundwaterAspect"] == "kwantiteit"
    assert (
        response_data["sourcedocument_data"]["measuringPoints"][0]["measuringPointCode"]
        == "GMW000000038946"
    )


@pytest.mark.django_db
def test_uploadtask_view_post_valid_data2(api_client, user, userprofile, organisation):
    """Test posting on the uploadtask enpoint
    Note: userprofile needs to be used as fixture for this test
    """
    api_client.force_authenticate(user=user)
    url = "/api/uploadtasks/"

    data = {
        "bro_domain": "GMN",
        "project_number": "1",
        "registration_type": "GMW_Lengthening",
        "request_type": "registration",
        "metadata": {
            "broId": "GMW000000084957",
            "projectNumber": "1255",
            "qualityRegime": "IMBRO",
            "requestReference": "BROSTAR_Request",
            "deliveryAccountableParty": "27376655",
        },
        "sourcedocument_data": {
            "eventDate": "2025-08-12",
            "monitoringTubes": [
                {
                    "glue": "geen",
                    "tubeNumber": "1",
                    "tubeMaterial": "pvc",
                    "tubeTopDiameter": "",
                    "tubeTopPosition": "0.700",
                    "variableDiameter": "",
                    "plainTubePartLength": "1.69",
                    "tubeTopPositioningMethod": "waterpassing0tot2cm",
                }
            ],
        },
        "data_owner": organisation.uuid,
    }

    data["sourcedocument_data"]["monitoringTubes"][0].pop("tubeTopDiameter")
    data["sourcedocument_data"]["monitoringTubes"][0].pop("variableDiameter")

    response = api_client.post(url, data, format="json")

    assert response.status_code == status.HTTP_201_CREATED

    # Additional check to assert the returned data
    response_data = response.json()
    assert response_data["bro_domain"] == data["bro_domain"]
    assert response_data["project_number"] == data["project_number"]
    assert response_data["registration_type"] == data["registration_type"]
    assert response_data["request_type"] == data["request_type"]
    assert response_data["metadata"] == data["metadata"]
    assert response_data["sourcedocument_data"] == data["sourcedocument_data"]
    assert response_data["data_owner"] == str(organisation.uuid)


@pytest.mark.django_db
def test_uploadtask_view_post_valid_gld_addition_data(
    api_client, user, userprofile, organisation
):
    """Test posting on the uploadtask enpoint
    Note: userprofile needs to be used as fixture for this test
    """
    api_client.force_authenticate(user=user)
    url = "/api/uploadtasks/"

    data = {
        "bro_domain": "GLD",
        "project_number": "1",
        "registration_type": "GLD_Addition",
        "request_type": "registration",
        "metadata": {
            "requestReference": "test",
            "deliveryAccountableParty": "12345678",
            "qualityRegime": "IMBRO",
            "broId": "GLD00000001234",
        },
        "sourcedocument_data": {
            "beginPosition": "2021-01-19",
            "date": "2025-01-09",
            "endPosition": "2025-01-09",
            "investigatorKvk": "24483298",
            "observationType": "reguliereMeting",
            "processReference": "NPR_ISO.TR23211v2009",
            "evaluationProcedure": "oordeelDeskundig",
            "measurementInstrumentType": "drukSensor",
            "airPressureCompensationType": "None",
            "resultTime": "2025-01-09T09:52:00+01:00",
            "timeValuePairs": [
                {
                    "censorReason": None,
                    "censoringLimitvalue": None,
                    "statusQualityControl": "onbeslist",
                    "time": "2021-01-19T09:16:00+01:00",
                    "value": -1.8,
                },
                {
                    "censorReason": None,
                    "censoringLimitvalue": None,
                    "statusQualityControl": "onbeslist",
                    "time": "2021-02-04T09:55:00+01:00",
                    "value": -1.72,
                },
            ],
            "validationStatus": "voorlopig",
        },
        "data_owner": organisation.uuid,
    }

    response = api_client.post(url, data, format="json")
    print(response.json())
    assert response.status_code == status.HTTP_201_CREATED

    # Additional check to assert the returned data
    response_data = response.json()
    assert response_data["bro_domain"] == data["bro_domain"]
    assert response_data["project_number"] == data["project_number"]
    assert response_data["registration_type"] == data["registration_type"]
    assert response_data["request_type"] == data["request_type"]
    assert response_data["metadata"] == data["metadata"]
    assert isinstance(response_data["sourcedocument_data"]["observationId"], str)
    assert isinstance(
        response_data["sourcedocument_data"]["measurementTimeseriesId"], str
    )
    assert isinstance(response_data["sourcedocument_data"]["observationProcessId"], str)
    assert (
        response_data["sourcedocument_data"]["measurementInstrumentType"]
        == data["sourcedocument_data"]["measurementInstrumentType"]
    )
    assert response_data["sourcedocument_data"]["airPressureCompensationType"] is None
    assert (
        response_data["sourcedocument_data"]["timeValuePairs"]
        == data["sourcedocument_data"]["timeValuePairs"]
    )
    assert response_data["data_owner"] == str(organisation.uuid)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "registration_type", ["GLD_Closure", "FRD_Closure", "GPD_EndRegistration"]
)
def test_uploadtask_view_post_without_sourcedocument_data(
    api_client, user, userprofile, organisation, registration_type
):
    api_client.force_authenticate(user=user)
    data = {
        "bro_domain": registration_type[:3],
        "project_number": "1",
        "registration_type": registration_type,
        "request_type": "registration",
        "metadata": {
            "requestReference": "test",
            "deliveryAccountableParty": "12345678",
            "qualityRegime": "IMBRO",
        },
    }

    response = api_client.post("/api/uploadtasks/", data, format="json")

    assert response.status_code == status.HTTP_201_CREATED
    assert response.json()["sourcedocument_data"] == {}


@pytest.mark.django_db
@pytest.mark.parametrize("registration_type", ["GLD_Closure", "GPD_EndRegistration"])
def test_uploadtask_view_ignores_sourcedocument_data_without_fields(
    api_client, user, userprofile, organisation, registration_type
):
    api_client.force_authenticate(user=user)
    data = {
        "bro_domain": registration_type[:3],
        "project_number": "1",
        "registration_type": registration_type,
        "request_type": "registration",
        "metadata": {
            "requestReference": "test",
            "deliveryAccountableParty": "12345678",
            "qualityRegime": "IMBRO",
        },
        "sourcedocument_data": {"unused": "input"},
    }

    response = api_client.post("/api/uploadtasks/", data, format="json")

    assert response.status_code == status.HTTP_201_CREATED
    assert response.json()["sourcedocument_data"] == {}


def _move_upload_data(sourcedocument_data):
    return {
        "bro_domain": "GUF",
        "project_number": "1",
        "registration_type": "GUF_Closure",
        "request_type": "move",
        "metadata": {
            "requestReference": "test",
            "deliveryAccountableParty": "12345678",
            "qualityRegime": "IMBRO",
            "broId": "GUF000000000001",
            "correctionReason": "eigenCorrectie",
        },
        "sourcedocument_data": sourcedocument_data,
    }


@pytest.mark.django_db
def test_uploadtask_view_move_keeps_date_to_be_corrected(
    api_client, user, userprofile, organisation
):
    """GUF data is stored via model_dump, which must not drop dateToBeCorrected."""
    api_client.force_authenticate(user=user)
    data = _move_upload_data(
        {"endTime": "2024-05-01", "dateToBeCorrected": "2024-01-01"}
    )

    response = api_client.post("/api/uploadtasks/", data, format="json")

    assert response.status_code == status.HTTP_201_CREATED
    assert response.json()["sourcedocument_data"] == {
        "endTime": "2024-05-01",
        "dateToBeCorrected": "2024-01-01",
    }


@pytest.mark.django_db
def test_uploadtask_view_move_requires_date_to_be_corrected(
    api_client, user, userprofile, organisation
):
    api_client.force_authenticate(user=user)
    data = _move_upload_data({"endTime": "2024-05-01"})

    response = api_client.post("/api/uploadtasks/", data, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_uploadtask_view_post_invalid_data(api_client, user, userprofile, organisation):
    """Test posting on the uploadtasks enpoint
    Note: userprofile needs to be used as fixture for this test
    """
    api_client.force_authenticate(user=user)
    url = "/api/uploadtasks/"

    # test the serializer check
    data = {
        "bro_domain": "non-existing",
        "project_number": "1",
        "registration_type": "GMN_StartRegistration",
        "request_type": "non-existing",
        "metadata": {},
        "sourcedocument_data": {},
        "data_owner": organisation.uuid,
    }

    response = api_client.post(url, data, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST

    # Test the pydantic model validation by sending an incomplete metadata
    data = {
        "bro_domain": "non-existing",
        "project_number": "1",
        "registration_type": "GMN_StartRegistration",
        "request_type": "GMN_StartRegistration",
        "metadata": {
            "requestReference": "test",
            "deliveryAccountableParty": "12345678",
        },
        "sourcedocument_data": {},
        "data_owner": organisation.uuid,
    }

    response = api_client.post(url, data, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
@patch("api.bro_upload.utils.check_delivery_status")
def test_uploadtask_check_status(
    mock_check_delivery_status, api_client, user, userprofile, organisation
):
    """Test post on uploadtasks/check-status endpoint
    Note: userprofile needs to be used as fixture for this test
    """
    api_client.force_authenticate(user=user)

    upload_task_instance = api_models.UploadTask.objects.create(
        bro_domain="GMN",
        project_number="1",
        registration_type="GMN_StartRegistration",
        request_type="registration",
        metadata={},
        sourcedocument_data={},
        data_owner=organisation,
        bro_id="GMN1234",
        status="PENDING",
    )

    url = reverse(
        "api:uploadtask-check-status", kwargs={"uuid": upload_task_instance.uuid}
    )

    # A pending task is restarted and returns 202 Accepted.
    response = api_client.post(url)
    assert response.status_code == status.HTTP_202_ACCEPTED
    assert upload_task_instance.log == "Starting task."

    # SHOULD NEVER REMAIN ON PENDING AS POST SAVE SHOULD THEN SET IT TO PROCESSING AND START A TASK.

    # Finished tasks return their current state with 200 OK.
    upload_task_instance.status = "COMPLETED"
    upload_task_instance.save()

    response = api_client.post(url)
    assert response.status_code == status.HTTP_200_OK

    # Failed tasks also return their current state with 200 OK.
    upload_task_instance.status = "FAILED"
    upload_task_instance.save()

    response = api_client.post(url)
    assert response.status_code == status.HTTP_200_OK


@pytest.mark.django_db
@patch("api.bro_upload.utils.check_delivery_status")
def test_uploadtask_check_status_unfinished_failed(
    mock_check_delivery_status, api_client, user, userprofile, organisation
):
    """Test post on uploadtasks/check-status endpoint
    Note: userprofile needs to be used as fixture for this test
    """
    api_client.force_authenticate(user=user)

    upload_task_instance = api_models.UploadTask.objects.create(
        bro_domain="GMN",
        project_number="1",
        registration_type="GMN_StartRegistration",
        request_type="registration",
        metadata={},
        sourcedocument_data={},
        data_owner=organisation,
        bro_id="GMN1234",
        status="UNFINISHED",
        progress=95.0,
        log="Check manually",
    )

    url = reverse(
        "api:uploadtask-check-status", kwargs={"uuid": upload_task_instance.uuid}
    )

    # A BRO failure updates the task and returns 200 OK.
    mock_check_delivery_status.return_value = {
        "brondocuments": [
            {
                "errors": ["ERROR!!!"],
                "status": "NIET-VALIDE",
                "broId": "GMN1234",
            }
        ],
        "status": "FAILED",
    }

    response = api_client.post(url)
    assert response.status_code == status.HTTP_200_OK
    assert (
        response.data["message"]
        == "The upload failed. Check the detail page for more info."
    )

    upload_task_instance.refresh_from_db()
    assert upload_task_instance.status == "FAILED"
    assert upload_task_instance.log == "The delivery failed"
    assert upload_task_instance.bro_errors == "['ERROR!!!']"


@pytest.mark.django_db
@patch("api.bro_upload.utils.check_delivery_status")
def test_uploadtask_check_status_unfinished_complete(
    mock_check_delivery_status, api_client, user, userprofile, organisation
):
    """Test post on uploadtasks/check-status endpoint
    Note: userprofile needs to be used as fixture for this test
    """
    api_client.force_authenticate(user=user)

    upload_task_instance = api_models.UploadTask.objects.create(
        bro_domain="GMN",
        project_number="1",
        registration_type="GMN_StartRegistration",
        request_type="registration",
        metadata={},
        sourcedocument_data={},
        data_owner=organisation,
        bro_id="GMN1234",
        status="UNFINISHED",
        progress=95.0,
        log="Check manually",
    )

    url = reverse(
        "api:uploadtask-check-status", kwargs={"uuid": upload_task_instance.uuid}
    )

    # Check 200 response for status = UNFINISHED -> FINISHED
    mock_check_delivery_status.return_value = {
        "brondocuments": [
            {
                "errors": [],
                "status": "OPGENOMEN_LVBRO",
                "broId": "GMN1234",
            }
        ],
        "status": "DOORGELEVERD",
    }

    response = api_client.post(url)
    assert response.status_code == status.HTTP_200_OK

    upload_task_instance.refresh_from_db()
    assert upload_task_instance.status == "COMPLETED"
    assert upload_task_instance.log == f"Upload geslaagd: {upload_task_instance.bro_id}"
    assert upload_task_instance.progress == 100.00

    # Set status to unfinished again, as it was updated in the previous call.
    upload_task_instance.status = "UNFINISHED"
    upload_task_instance.save()

    # A successful status check that remains unfinished is still a 200 response.
    mock_check_delivery_status.return_value = {
        "brondocuments": [
            {
                "errors": [],
                "status": "NOTFINISHEDYET",
                "broId": "GMN1234",
            }
        ],
        "status": "DOORGELEVERD",
    }

    response = api_client.post(url)
    assert response.status_code == status.HTTP_200_OK
    assert response.data["message"] == (
        "The upload is still not completely handled in the BRO. "
        "Check the status later again."
    )


@pytest.mark.django_db
@patch("api.bro_upload.utils.check_delivery_status", return_value=None)
def test_uploadtask_check_status_bro_unavailable(
    mock_check_delivery_status, api_client, user, userprofile, organisation
):
    api_client.force_authenticate(user=user)
    upload_task_instance = api_models.UploadTask.objects.create(
        bro_domain="GMN",
        project_number="1",
        registration_type="GMN_StartRegistration",
        request_type="registration",
        metadata={},
        sourcedocument_data={},
        data_owner=organisation,
        status="UNFINISHED",
        bro_delivery_url="https://example.test/deliveries/1",
    )
    url = reverse(
        "api:uploadtask-check-status", kwargs={"uuid": upload_task_instance.uuid}
    )

    response = api_client.post(url)

    assert response.status_code == status.HTTP_502_BAD_GATEWAY
    upload_task_instance.refresh_from_db()
    assert upload_task_instance.status == "UNFINISHED"
    mock_check_delivery_status.assert_called_once()


@pytest.mark.django_db
def test_uploadtask_state_view(api_client, user, userprofile, organisation):
    """Test get on uploadtasks/state endpoint"""
    api_client.force_authenticate(user=user)

    upload_task_instance = api_models.UploadTask.objects.create(
        bro_domain="GMN",
        project_number="1",
        registration_type="GMN_StartRegistration",
        request_type="registration",
        metadata={},
        sourcedocument_data={},
        data_owner=organisation,
        bro_id="GMN1234",
        status="UNFINISHED",
        progress=95.0,
        log="Check manually",
    )

    url = reverse("api:uploadtask-list")
    print(url)

    state_url = f"{url}{upload_task_instance.uuid}/state/"

    response = api_client.get(state_url)
    assert response.status_code == status.HTTP_200_OK
    assert str(response.data["uuid"]) == str(upload_task_instance.uuid)
    assert response.data["status"] == upload_task_instance.status
    assert str(response.data["bro_id"]) == str(upload_task_instance.bro_id)
    assert str(response.data["log"]) == str(upload_task_instance.log)
    assert str(response.data["bro_errors"]) == str(upload_task_instance.bro_errors)
