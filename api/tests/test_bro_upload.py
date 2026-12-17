from xml.etree import ElementTree

from api.bro_upload import object_upload, utils
from api.choices import registration_type_datamodel_mapping


def test_xml_generator1():
    generator = object_upload.XMLGenerator(
        registration_type="GMN_StartRegistration",
        request_type="registration",
        metadata={
            "requestReference": "test",
            "deliveryAccountableParty": "27376655",
            "qualityRegime": "IMBRO/A",
        },
        sourcedocs_data={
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
                },
                {
                    "measuringPointCode": "GMW000000038946",
                    "broId": "GMW000000038946",
                    "tubeNumber": "2",
                },
            ],
        },
    )

    assert generator.create_xml_file()
    assert generator.status == "COMPLETED"


def test_xml_generator2():
    """Tests a non existing combination of registration_type and request type."""
    generator = object_upload.XMLGenerator(
        registration_type="GMN_StartRegistration",
        request_type="insert",
        metadata={},
        sourcedocs_data={},
    )
    generator.create_xml_file()

    assert generator.status == "FAILED"
    assert "does not exist" in generator.error_message


def test_xml_generator3():
    generator = object_upload.XMLGenerator(
        registration_type="GMW_Lengthening",
        request_type="registration",
        metadata={
            "requestReference": "GMW000000050650_Lengthening_1",
            "deliveryAccountableParty": "27376655",
            "broId": "GMW000000050650",
            "qualityRegime": "IMBRO/A",
            "underPrivilege": "ja",
        },
        sourcedocs_data={
            "eventDate": "1986-09-12",
            "monitoringTubes": [
                {
                    "tubeNumber": 2,
                    "variableDiameter": "nee",
                    "tubeTopPosition": "1.700",
                    "tubeTopPositioningMethod": "onbekend",
                    "tubeMaterial": "pvc",
                    "glue": "onbekend",
                    "plainTubePartLength": "19.510",
                }
            ],
        },
    )

    assert generator.create_xml_file()
    assert generator.status == "COMPLETED"


def test_sad_registration_embeds_sikb_feature_collection():
    feature_collection = (
        "<imsikb0101:FeatureCollectionIMSIKB0101 "
        'xmlns:imsikb0101="http://www.sikb.nl/imsikb0101">'
        "<imsikb0101:metaData /></imsikb0101:FeatureCollectionIMSIKB0101>"
    )
    generator = object_upload.XMLGenerator(
        registration_type="SAD",
        request_type="registration",
        metadata={
            "requestReference": "request-1",
            "deliveryAccountableParty": "1234567",
            "qualityRegime": "IMBRO",
        },
        sourcedocs_data={
            "reportDate": "2024-06-28",
            "deliveryContext": "omgevingswet",
            "objectIdAccountableParty": "sad-1",
            "featureCollection": feature_collection,
        },
    )

    xml = generator.create_xml_file()

    root = ElementTree.fromstring(xml)
    sad_namespace = "http://www.broservices.nl/xsd/issad/1.1"
    sikb_namespace = "http://www.sikb.nl/imsikb0101"
    assert root.tag == f"{{{sad_namespace}}}registrationRequest"
    assert (
        root.find(
            f".//{{{sad_namespace}}}featureCollection/{{{sikb_namespace}}}"
            "FeatureCollectionIMSIKB0101"
        )
        is not None
    )
    assert generator.status == "COMPLETED"


def test_sad_replace_uses_correction_request_and_metadata():
    generator = object_upload.XMLGenerator(
        registration_type="SAD",
        request_type="replace",
        metadata={
            "requestReference": "request-1",
            "deliveryAccountableParty": "1234567",
            "broId": "SAD000000000001",
            "qualityRegime": "IMBRO/A",
            "underPrivilege": "nee",
            "correctionReason": "eigenCorrectie",
        },
        sourcedocs_data={
            "deliveryContext": "archiefoverdracht",
            "objectIdAccountableParty": "sad-1",
            "featureCollection": (
                "<imsikb0101:FeatureCollectionIMSIKB0101 "
                'xmlns:imsikb0101="http://www.sikb.nl/imsikb0101"/>'
            ),
        },
    )

    root = ElementTree.fromstring(generator.create_xml_file())
    sad_namespace = "http://www.broservices.nl/xsd/issad/1.1"
    sadcom_namespace = "http://www.broservices.nl/xsd/sadcommon/1.1"
    assert root.tag == f"{{{sad_namespace}}}correctionRequest"
    assert root.find(f"{{{sadcom_namespace}}}broId").text == "SAD000000000001"
    assert root.find(f"{{{sad_namespace}}}correctionReason").text == "eigenCorrectie"


def test_sld_example_request_templates_render_expected_source_document_types():
    sld_namespace = "http://www.broservices.nl/xsd/issld/1.0"
    sldcom_namespace = "http://www.broservices.nl/xsd/sldcommon/1.0"
    feature_collection = (
        "<imsikb0101:FeatureCollectionIMSIKB0101 "
        'xmlns:imsikb0101="http://www.sikb.nl/imsikb0101"/>'
    )
    report_data = {
        "objectIdAccountableParty": "sld-1",
        "deliveryContext": "WetBodembescherming",
        "featureCollection": feature_collection,
    }
    event_data = {"eventDate": "2025-06-05"}
    event_with_collection = {
        **event_data,
        "featureCollection": feature_collection,
    }
    cases = [
        ("SLD_CompleteReport", "registration", report_data, "registrationRequest"),
        ("SLD_CompleteReport", "replace", report_data, "replaceRequest"),
        ("SLD_StartReport", "registration", report_data, "registrationRequest"),
        ("SLD_StartReport", "replace", report_data, "replaceRequest"),
        (
            "SLD_ChangeSoilLocationData",
            "registration",
            event_with_collection,
            "registrationRequest",
        ),
        (
            "SLD_ChangeSoilLocationData",
            "replace",
            event_with_collection,
            "replaceRequest",
        ),
        (
            "SLD_ChangeSoilLocationData",
            "move",
            {**event_with_collection, "dateToBeCorrected": "2025-06-04"},
            "moveRequest",
        ),
        (
            "SLD_ChangeSoilLocationData",
            "delete",
            event_with_collection,
            "deleteRequest",
        ),
        (
            "SLD_NewDecision",
            "registration",
            event_with_collection,
            "registrationRequest",
        ),
        ("SLD_NewDecision", "replace", event_with_collection, "replaceRequest"),
        (
            "SLD_NewDecision",
            "move",
            {**event_with_collection, "dateToBeCorrected": "2025-06-04"},
            "moveRequest",
        ),
        (
            "SLD_NewDecision",
            "delete",
            event_with_collection,
            "deleteRequest",
        ),
        (
            "SLD_SoilLocationFinalisation",
            "registration",
            event_data,
            "registrationRequest",
        ),
        (
            "SLD_SoilLocationFinalisation",
            "move",
            {**event_data, "dateToBeCorrected": "2025-06-04"},
            "moveRequest",
        ),
        ("SLD_SoilLocationFinalisation", "insert", event_data, "insertRequest"),
    ]

    for registration_type, request_type, sourcedocs_data, expected_root in cases:
        metadata = {
            "requestReference": "request-1",
            "deliveryAccountableParty": "27376655",
            "qualityRegime": "IMBRO/A",
        }
        requires_bro_id = request_type in ("replace", "move", "delete", "insert") or (
            registration_type
            in {
                "SLD_ChangeSoilLocationData",
                "SLD_NewDecision",
                "SLD_SoilLocationFinalisation",
            }
        )
        if requires_bro_id:
            metadata["broId"] = "SLD000000012349"
        if request_type in ("replace", "move", "delete", "insert"):
            metadata.update(
                {
                    "correctionReason": "eigenCorrectie",
                }
            )
        generator = object_upload.XMLGenerator(
            registration_type=registration_type,
            request_type=request_type,
            metadata=metadata,
            sourcedocs_data=sourcedocs_data,
        )

        root = ElementTree.fromstring(generator.create_xml_file())
        source_document = root.find(f"{{{sld_namespace}}}sourceDocument")

        assert root.tag == f"{{{sld_namespace}}}{expected_root}"
        assert source_document[0].tag == f"{{{sldcom_namespace}}}{registration_type}"
        assert generator.status == "COMPLETED"
        assert registration_type in registration_type_datamodel_mapping
        if request_type == "move":
            assert root[-1][0].tag == f"{{{sldcom_namespace}}}date"


def test_simplify_validation_errors():
    input_data = [
        {
            "type": "missing",
            "loc": ["requestReference"],
            "msg": "Field required",
            "input": {},
            "url": "https://errors.pydantic.dev/2.7/v/missing",
        },
        {
            "type": "missing",
            "loc": ["deliveryAccountableParty"],
            "msg": "Field required",
            "input": {},
            "url": "https://errors.pydantic.dev/2.7/v/missing",
        },
        {
            "type": "missing",
            "loc": ["qualityRegime"],
            "msg": "Field required",
            "input": {},
            "url": "https://errors.pydantic.dev/2.7/v/missing",
        },
    ]
    expected_output = {
        "requestReference": "Field required",
        "deliveryAccountableParty": "Field required",
        "qualityRegime": "Field required",
    }

    output = utils.simplify_validation_errors(input_data)

    assert output == expected_output
