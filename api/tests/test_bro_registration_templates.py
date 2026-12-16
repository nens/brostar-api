import xml.etree.ElementTree as ET

import pytest

from api.bro_upload.object_upload import XMLGenerator
from api.bro_upload.upload_datamodels import (
    BHRP,
    CPT,
    BHRGTCompleteReportV1,
    SFRCompleteReportV1,
)


def render_xml(registration_type, request_type, sourcedocs_data):
    generator = XMLGenerator(
        registration_type=registration_type,
        request_type=request_type,
        metadata={
            "requestReference": "test",
            "deliveryAccountableParty": "12345678",
            "broId": "BRO123",
            "qualityRegime": "IMBRO",
            "correctionReason": "eigenCorrectie",
        },
        sourcedocs_data=sourcedocs_data.model_dump(mode="json", by_alias=True),
    )
    xml = generator.create_xml_file()
    assert generator.status == "COMPLETED", generator.error_message
    ET.fromstring(xml)
    return xml


def cpt_data():
    return CPT(
        object_id_accountable_party="projectX, sondering3",
        delivery_context="publiekeTaak",
        survey_purpose="infrastructuurLand",
        research_report_date="2017-09-02",
        cpt_standard="NEN5140",
        additional_investigation_performed="nee",
        delivered_location="54.120259 4.394531",
        horizontal_positioning_date="2015-08-23",
        horizontal_positioning_method="DGPS50tot200cm",
        local_vertical_reference_point="waterbodem",
        offset=2.01,
        vertical_datum="MSL",
        vertical_positioning_date="2015-08-23",
        vertical_positioning_method="AHN2",
        cone_penetrometer_survey={
            "dissipationTestPerformed": "ja",
            "finalProcessingDate": "2015-08-29",
            "cptMethod": "elektrischContinu",
            "qualityClass": "klasse1",
            "stopCriterion": "einddiepte",
            "trajectory": {"predrilledDepth": 0.3, "finalDepth": 10.0},
            "conePenetrometer": {
                "conePenetrometerType": "type X",
                "coneSurfaceArea": 1500,
                "coneDiameter": 35,
                "coneSurfaceQuotient": 0.58,
                "coneToFrictionSleeveDistance": 138,
                "frictionSleeveSurfaceArea": 19956,
                "frictionSleeveSurfaceQuotient": 1.0,
                "zeroLoadMeasurement": {
                    "coneResistanceBefore": -0.091,
                    "coneResistanceAfter": -0.097,
                    "localFrictionBefore": 0.004,
                    "localFrictionAfter": 0.006,
                },
            },
            "conePenetrationTestResult": {"values": "0.3,0.3", "elementCount": 1},
            "dissipationTests": [
                {
                    "phenomenonTime": "2015-08-23T10:06:41+02:00",
                    "penetrationLength": 0.35,
                    "dissipationTestResult": {
                        "values": "11.9,43.599",
                        "elementCount": 1,
                    },
                },
                {
                    "phenomenonTime": "2015-08-23T10:07:41+02:00",
                    "penetrationLength": 0.4,
                    "dissipationTestResult": {
                        "values": "12.9,44.599",
                        "elementCount": 1,
                    },
                },
            ],
            "procedure": {
                "interruptionProcessingPerformed": "nee",
                "expertCorrectionPerformed": "ja",
                "signalProcessingPerformed": "nee",
            },
            "parameters": {
                "penetrationLength": "ja",
                "depth": "ja",
                "elapsedTime": "ja",
                "coneResistance": "ja",
                "correctedConeResistance": "ja",
                "netConeResistance": "ja",
                "magneticFieldStrengthX": "ja",
                "magneticFieldStrengthY": "ja",
                "magneticFieldStrengthZ": "ja",
                "magneticFieldStrengthTotal": "ja",
                "electricalConductivity": "ja",
                "inclinationEw": "ja",
                "inclinationNs": "ja",
                "inclinationX": "ja",
                "inclinationY": "ja",
                "inclinationResultant": "ja",
                "magneticInclination": "ja",
                "magneticDeclination": "ja",
                "localFriction": "ja",
                "poreRatio": "ja",
                "temperature": "ja",
                "porePressureU1": "ja",
                "porePressureU2": "ja",
                "porePressureU3": "ja",
                "frictionRatio": "ja",
            },
            "phenomenonTime": "2015-08-23T10:03:59+02:00",
        },
    )


@pytest.mark.parametrize("request_type", ["registration", "replace"])
def test_cpt_mandatory_parameters_and_repeated_dissipation_ids(request_type):
    xml = render_xml("CPT", request_type, cpt_data())
    root = ET.fromstring(xml)

    cpt_ns = "http://www.broservices.nl/xsd/cptcommon/1.1"
    gml_ns = "http://www.opengis.net/gml/3.2"
    assert len(root.findall(f".//{{{cpt_ns}}}dissipationTest")) == 2
    assert root.find(f".//{{{cpt_ns}}}correctedConeResistance").text == "ja"

    ids = [
        value
        for element in root.iter()
        for key, value in element.attrib.items()
        if key == "id" or key == f"{{{gml_ns}}}id"
    ]
    assert len(ids) == len(set(ids))
    assert "None" not in xml


@pytest.mark.parametrize("request_type", ["registration", "replace"])
def test_bhr_gt_renders_plural_logs_and_nested_geology(request_type):
    data = BHRGTCompleteReportV1(
        object_id_accountable_party="bhrgt-1",
        delivery_context="publiekeTaak",
        survey_purpose="geotechnischOnderzoek",
        discipline="geotechniek",
        survey_procedure="NENENISO22475d1",
        site_characteristic_determined="nee",
        delivered_location={
            "location": "134750 477800",
            "horizontalPositioningDate": "2018-10-27",
            "horizontalPositioningMethod": "GPS200tot1000cm",
        },
        delivered_vertical_position={
            "localVerticalReferencePoint": "maaiveld",
            "offset": 1.303,
            "verticalDatum": "NAP",
            "verticalPositioningDate": "2018-10-27",
            "verticalPositioningMethod": "AHN3",
        },
        boring={
            "boringStartDate": "2018-10-27",
            "boringEndDate": "2018-10-27",
            "preparation": "geen",
            "trajectoryExcavated": "nee",
            "rockReached": "nee",
            "boringProcedures": ["SIKB2101vanafV3.3"],
            "boredIntervals": [
                {
                    "beginDepth": 0,
                    "endDepth": 5,
                    "boringTechnique": "mechanischDrukken",
                    "boredDiameter": 100,
                }
            ],
            "finalDepthBoring": 5,
            "stopCriterion": "einddiepte",
            "samplingProcedure": "NENENISO22475d1",
            "finalDepthSampling": 5,
            "subsurfaceContaminated": "nee",
            "boreholeCompleted": "ja",
            "sampledIntervals": [
                {
                    "beginDepth": 0,
                    "endDepth": 5,
                    "preTreatment": "geen",
                    "samplingMethod": "opDiepteKernen",
                    "samplingQuality": "klasseE",
                }
            ],
        },
        borehole_sample_description={
            "descriptionReportDate": "2018-10-27",
            "descriptionProcedures": ["ISO14688d1v2019c2020"],
            "descriptiveBoreholeLogs": [
                {
                    "descriptionQuality": "klasse2ongedifferentieerd",
                    "continuouslySampled": "nee",
                    "descriptionLocation": "veld",
                    "describedMaterial": "grondGesteente",
                    "layers": [
                        {
                            "upperBoundary": 0,
                            "upperBoundaryDetermination": "voorbepaald",
                            "lowerBoundary": 1,
                            "lowerBoundaryDetermination": "voorbepaald",
                            "anthropogenic": "nee",
                            "soil": {
                                "geotechnicalSoilName": "zand",
                                "tertiaryConstituents": ["glauconietWeinig"],
                                "colour": "lichtgeel",
                                "sandMedianClass": "middelgrof420tot630um",
                            },
                        }
                    ],
                }
            ],
        },
        research_report_date="2018-10-27",
    )
    xml = render_xml("BHR_GT_CompleteReport_V1", request_type, data)
    ns = "http://www.broservices.nl/xsd/bhrgtcommon/2.1"
    root = ET.fromstring(xml)
    assert len(root.findall(f".//{{{ns}}}descriptiveBoreholeLog")) == 1
    assert root.find(f".//{{{ns}}}geotechnicalSoilName").text == "zand"
    assert root.find(f".//{{{ns}}}tertiaryConstituent").text == "glauconietWeinig"


@pytest.mark.parametrize("request_type", ["registration", "replace"])
def test_sfr_renders_homogeneous_material_and_site_fields(request_type):
    data = SFRCompleteReportV1(
        object_id_accountable_party="sfr-1",
        delivery_context="publiekeTaak",
        survey_purpose="bodemkundigOnderzoek",
        discipline="bodemkunde",
        fieldwork_date="2018-01-01",
        litter_layer_investigated="nee",
        delivered_location={
            "location": "134750 477800",
            "horizontalPositioningDate": "2018-01-01",
            "horizontalPositioningMethod": "GPS200tot1000cm",
        },
        delivered_vertical_position={
            "localVerticalReferencePoint": "maaiveld",
            "offset": 0,
            "verticalDatum": "NAP",
            "verticalPositioningDate": "2018-01-01",
            "verticalPositioningMethod": "AHN3",
        },
        soil_uncovering={
            "endDepthSoilFace": 2.25,
            "outcropType": "kuil",
        },
        site_characteristic={
            "soilUse": "bos",
            "artificialDrainage": "drainageOnbekend",
            "positionOnGroundBody": "onbekend",
            "surfaceLevelShifted": "geen",
            "tracesOfChurningPresent": "onbekend",
            "hydrologicalSetting": "regenwaterInfiltratieAfvoer",
            "landscapeElement": "houtwal",
        },
        soil_face_description={
            "descriptionReportDate": "2018",
            "descriptionProcedure": "AlterraTD19Av1995",
            "artificiallyHumidified": "nee",
            "fractionDistributionDetermined": "nee",
            "lowerBoundarySandFraction": "50",
            "soilProfile": {
                "descriptionQuality": "standaard",
                "rootableDepthReached": "onbekend",
                "meanHighestGroundwaterLevelReached": "onbekend",
                "horizonRepetition": "onbekend",
                "sequenceDisturbed": "onbekend",
                "compactionPresent": "onbekend",
                "localPhenomena": ["onbekend"],
                "soilLayers": [
                    {
                        "upperBoundary": 0,
                        "lowerBoundary": 2.25,
                        "upperBoundaryDetermination": "onbekend",
                        "lowerBoundaryDetermination": "waargenomenGeleidelijkMinstens10cm",
                        "lowerBoundaryShape": "regelmatigNietGespecificeerd",
                        "layerDiscontinuous": "onbekend",
                        "anthropogenic": "onbekend",
                        "slant": "onbekend",
                        "soilLife": ["wormen"],
                        "rooted": "onbekend",
                        "homogeneousMaterial": {
                            "specialMaterial": "oer",
                            "depositionalCharacteristic": "glaciaal",
                            "estimatedSaturatedPermeability": 0.5,
                        },
                    }
                ],
            },
            "soilClassification": {
                "codeGroup": "zandgrondKalkloos",
                "classificationCode": "s4t43x",
                "specialFeatureTop": "zanddek",
                "soilClass": "akkereerdgrond",
                "textureClass": "zandLeemarmMatigFijn",
                "reworkingClass": "geen",
                "groundwaterTableClass": "IIIb",
                "specialFeatureSite": "geen",
                "specialFeatureBottoms": [
                    {"specialFeature": "keileemPotklei", "beginDepth": 0.7}
                ],
            },
        },
        research_report_date="2018-01-01",
    )
    xml = render_xml("SFR_CompleteReport_V1", request_type, data)
    ns = "http://www.broservices.nl/xsd/sfrcommon/2.0"
    root = ET.fromstring(xml)
    assert root.find(f".//{{{ns}}}hydrologicalSetting").text == (
        "regenwaterInfiltratieAfvoer"
    )
    assert root.find(f".//{{{ns}}}estimatedSaturatedPermeability").text == "0.5"
    assert root.find(f".//{{{ns}}}soilLife").text == "wormen"


@pytest.mark.parametrize("request_type", ["registration", "replace"])
def test_bhr_p_includes_optional_water_depth(request_type):
    data = BHRP(
        object_id_accountable_party="bhrp-1",
        delivery_context="publiekeTaak",
        survey_purpose="bodemkaartNederland",
        discipline="bodemkunde",
        research_report_date="2018-01-01",
        site_characteristic_determined="nee",
        litter_layer_investigated="nee",
        delivered_location={
            "location": "134750 477800",
            "horizontalPositioningDate": "2018-01-01",
            "horizontalPositioningMethod": "GPS200tot1000cm",
        },
        delivered_vertical_position={
            "localVerticalReferencePoint": "waterbodem",
            "offset": 1.303,
            "waterDepth": 0.0,
            "verticalDatum": "NAP",
            "verticalPositioningDate": "2018-01-01",
            "verticalPositioningMethod": "AHN3",
        },
        boring={
            "boringStartDate": "2018-01-01",
            "boringEndDate": "2018-01-01",
            "casingUsed": "nee",
            "flushingMedium": "geen",
            "stopCriterion": "einddiepte",
            "trajectoryRemoved": "nee",
            "boringProcedure": {"boringStandard": "geen"},
            "boredTrajectory": {"beginDepth": 0, "endDepth": 1},
            "boringTools": [
                {
                    "boringToolType": "edelmanboor",
                    "boringToolDiameter": 70,
                    "boredIntervals": [{"beginDepth": 0, "endDepth": 1}],
                }
            ],
        },
    )
    xml = render_xml("BHR_P", request_type, data)
    ns = "http://www.broservices.nl/xsd/bhrcommon/2.0"
    root = ET.fromstring(xml)
    assert root.find(f".//{{{ns}}}waterDepth").text == "0.0"
