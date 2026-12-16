import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from .type_helpers import (
    BroDomainOptions,
    CorrectionReasonOptions,
    DesignLoopTypeOptions,
    DisplacementDirectionOptions,
    FilterTypeOptions,
    GUFDeliveryContextOptions,
    IndicationYesNoOptions,
    InstallationFunctionOptions,
    LegalTypeOptions,
    LimitSymbolOptions,
    MethodOptions,
    PubliclyAvailableOptions,
    QualityRegimeOptions,
    RegistrationTypeOptions,
    RelativeTemperatureOptions,
    RequestTypeOptions,
    TemperatureOptions,
    UsageTypeOptions,
    WaterInOutOptions,
    WellFunctionOptions,
)


## Uploadtask models
def to_camel(string: str) -> str:
    parts = string.split("_")
    return parts[0] + "".join(word.capitalize() for word in parts[1:])


class CamelModel(BaseModel):
    model_config = ConfigDict(
        validate_by_name=True,
        extra="ignore",
        alias_generator=to_camel,
    )


## Uploadtask models
class UploadTaskMetadata(CamelModel):
    request_reference: str
    delivery_accountable_party: str | None = None
    bro_id: str | None = None
    quality_regime: QualityRegimeOptions
    correction_reason: CorrectionReasonOptions | None = None
    under_privilege: IndicationYesNoOptions = "nee"


class MoveRequestData(CamelModel):
    """Extra data that only move requests carry next to the sourcedocument data.

    The sourcedocument datamodels describe the registration/replace/insert
    payloads; move-specific fields are validated here instead.
    """

    date_to_be_corrected: str


class GARBulkUploadMetadata(CamelModel):
    request_reference: str
    quality_regime: QualityRegimeOptions
    delivery_accountable_party: str | None = None
    quality_control_method: str | None = None
    groundwater_monitoring_nets: list[str] = []
    sampling_operator: int | None = None


class GLDBulkUploadMetadata(CamelModel):
    request_reference: str
    quality_regime: QualityRegimeOptions
    delivery_accountable_party: str | None = None
    bro_id: str


class GMNBulkUploadMetadata(CamelModel):
    request_reference: str
    quality_regime: QualityRegimeOptions
    delivery_accountable_party: str | None = None
    bro_id: str


class GLDBulkUploadSourcedocumentData(CamelModel):
    validation_status: str | None = None
    investigator_kvk: str
    observation_type: str
    evaluation_procedure: str
    measurement_instrument_type: str
    process_reference: str
    air_pressure_compensation_type: str | None = None
    begin_position: str | None = None
    end_position: str | None = None
    result_time: str | None = None


# GMN sourcedocs_data
class MeasuringPoint(CamelModel):
    measuring_point_code: str
    bro_id: str
    tube_number: int


class GMNStartregistration(CamelModel):
    object_id_accountable_party: str
    name: str
    delivery_context: str
    monitoring_purpose: str
    groundwater_aspect: str
    start_date_monitoring: str
    measuring_points: list[MeasuringPoint]


class GMNMeasuringPoint(CamelModel):
    event_date: str
    measuring_point_code: str
    bro_id: str
    tube_number: int


class GMNMeasuringPointEndDate(CamelModel):
    event_date: str | None = None
    measuring_point_code: str


class GMNTubeReference(CamelModel):
    event_date: str
    measuring_point_code: str
    bro_id: str
    tube_number: int


class GMNClosure(CamelModel):
    end_date_monitoring: str


# GMW sourcedocs_data
class Electrode(CamelModel):
    electrode_number: int
    electrode_packing_material: str
    electrode_status: str
    electrode_position: float | None = None


class GeoOhmCable(CamelModel):
    cable_number: int
    electrodes: list[Electrode]


class MonitoringTube(CamelModel):
    tube_number: int
    tube_type: str
    artesian_well_cap_present: str
    sediment_sump_present: str
    number_of_geo_ohm_cables: int = 0
    tube_top_diameter: int | None = None
    variable_diameter: str | None = None
    tube_status: str
    tube_top_position: float
    tube_top_positioning_method: str
    tube_packing_material: str
    tube_material: str
    glue: str
    screen_length: float
    sock_material: str
    plain_tube_part_length: float
    sediment_sump_length: float | None = None
    geo_ohm_cables: list[GeoOhmCable] | None = None

    # Newly added in GMW1.1
    screen_protection: str | None = None


class GMWConstruction(CamelModel):
    object_id_accountable_party: str
    delivery_context: str
    construction_standard: str
    initial_function: str
    number_of_monitoring_tubes: int
    ground_level_stable: str
    nitg_code: str | None = None
    well_stability: str | None = None
    owner: str | None = None
    maintenance_responsible_party: str | None = None
    well_head_protector: str
    well_construction_date: str
    delivered_location: str  # X -7000 to 289000 and Y 289000 629000
    horizontal_positioning_method: str
    local_vertical_reference_point: str = "NAP"
    offset: float = 0.000
    vertical_datum: str = "NAP"
    ground_level_position: float | None = None
    ground_level_positioning_method: str
    monitoring_tubes: list["MonitoringTube"]

    # Newly added in GMW1.1
    geometric_data_publicly_available: str | None = None
    is_abroad: str | None = None
    related_surveys: list[str] | None = None


# noqa: N815 - Using mixedCase to match API requirements
class GMWEvent(CamelModel):
    event_date: str


class ElectrodeStatusElectrode(CamelModel):
    cable_number: int
    electrode_number: int
    tube_number: int
    electrode_status: str


# noqa: N815 - Using mixedCase to match API requirements
class GMWElectrodeStatus(GMWEvent):
    electrodes: list[ElectrodeStatusElectrode]


class GMWGroundLevel(GMWEvent):
    well_stability: Literal["stabielNAP"] = "stabielNAP"
    ground_level_stable: Literal["nee"] = "nee"
    ground_level_position: float
    ground_level_positioning_method: str


class GMWGroundLevelMeasuring(GMWEvent):
    ground_level_position: float
    ground_level_positioning_method: str


class GMWInsertionTube(CamelModel):
    tube_number: int
    tube_top_position: float
    tube_top_positioning_method: str
    inserted_part_length: float
    inserted_part_diameter: int
    inserted_part_material: str


class GMWInsertion(GMWEvent):
    monitoring_tubes: list[GMWInsertionTube]


class MonitoringTubeLengthening(CamelModel):
    tube_number: int
    variable_diameter: str | None = None
    tube_top_diameter: int | None = None
    tube_top_position: float
    tube_top_positioning_method: str
    tube_material: str | None = None
    glue: str | None = None
    plain_tube_part_length: float


class GMWLengthening(GMWEvent):
    well_head_protector: str | None = None
    monitoring_tubes: list[MonitoringTubeLengthening]


class GMWMaintainer(GMWEvent):
    maintenance_responsible_party: str


class GMWOwner(GMWEvent):
    owner: str


class MonitoringTubePositions(CamelModel):
    tube_number: int
    tube_top_position: float
    tube_top_positioning_method: str

    @field_validator("tube_top_positioning_method")
    def validate_tube_top_positioning_method(cls, value):
        if value == "afgeleidSbl":
            raise ValueError(
                "tubeTopPositioningMethod mag niet de waarde 'afgeleidSbl' hebben"
            )
        return value


class GMWPositions(GMWEvent):
    well_stability: Literal["instabiel"] = "instabiel"
    ground_level_stable: Literal["nee"] = "nee"
    ground_level_position: float
    ground_level_positioning_method: str
    monitoring_tubes: list[MonitoringTubePositions]

    ## Add more validation, ground_level_positioning_method cannot be 'geen'
    @field_validator("ground_level_positioning_method")
    def validate_ground_level_positioning_method(cls, value):
        if value == "geen":
            raise ValueError(
                "groundLevelPositioningMethod mag niet de waarde 'geen' hebben"
            )
        return value

    ## And the tube numbers within monitoring_tubes should be unique
    @field_validator("monitoring_tubes")
    def validate_unique_tube_numbers(cls, value):
        tube_numbers = [tube.tube_number for tube in value]
        if len(tube_numbers) != len(set(tube_numbers)):
            raise ValueError("De buizen moeten unieke nummers hebben")
        return value


class GMWPositionsMeasuring(GMWEvent):
    monitoring_tubes: list[MonitoringTubePositions]
    ground_level_position: float | None = None
    ground_level_positioning_method: str | None = None


class GMWRemoval(GMWEvent):
    pass


class GMWSubsequentAdditionalSurvey(GMWEvent):
    related_surveys: list[str]


class GMWShift(GMWEvent):
    ground_level_position: float
    ground_level_positioning_method: str


class MonitoringTubeShortening(CamelModel):
    tube_number: int
    tube_top_position: float
    tube_top_positioning_method: str
    plain_tube_part_length: float


class GMWShortening(GMWEvent):
    well_head_protector: str | None = None
    monitoring_tubes: list[MonitoringTubeShortening]


class MonitoringTubeStatus(CamelModel):
    tube_number: int
    tube_status: str


class GMWTubeStatus(GMWEvent):
    monitoring_tubes: list[MonitoringTubeStatus]


class GMWWellHeadProtector(GMWEvent):
    well_head_protector: str


class RelatedSurvey(CamelModel):
    bro_id: str


class GMWAdditionalSurvey(GMWEvent):
    related_surveys: list[RelatedSurvey]


class FieldMeasurement(CamelModel):
    parameter: int
    unit: str
    field_measurement_value: float
    quality_control_status: str


class FieldResearch(CamelModel):
    sampling_date_time: str | datetime
    sampling_operator: str | None = None
    sampling_standard: str = "onbekend"
    pump_type: str = "onbekend"
    primary_colour: str | None = None
    secondary_colour: str | None = None
    colour_strength: str | None = None
    abnormality_in_cooling: str = "onbekend"
    abnormality_in_device: str = "onbekend"
    polluted_by_engine: str = "onbekend"
    filter_aerated: str = "onbekend"
    ground_water_level_dropped_too_much: str = "onbekend"
    abnormal_filter: str = "onbekend"
    sample_aerated: str = "onbekend"
    hose_reused: str = "onbekend"
    temperature_difficult_to_measure: str = "onbekend"
    field_measurements: list[FieldMeasurement] | None = None

    @field_validator("sampling_date_time", mode="before")
    def format_datetime(cls, value):
        if isinstance(value, datetime):
            return value.isoformat(sep="T", timespec="seconds")
        return value


class Analysis(CamelModel):
    parameter: str | int
    unit: str
    analysis_measurement_value: float | None = None
    limit_symbol: LimitSymbolOptions | None = None
    reporting_limit: str | float | None = None
    quality_control_status: str


class AnalysisProcess(CamelModel):
    date: str | date
    analytical_technique: str | None = None
    valuation_method: str | None = None
    analyses: list[Analysis]

    @field_validator("date", mode="before")
    def format_date(cls, value):
        if isinstance(value, date):
            return value.strftime("%Y-%m-%d")
        return value


class LaboratoryAnalysis(CamelModel):
    responsible_laboratory_kvk: str | None = None
    analysis_processes: list[AnalysisProcess] = []


class GAR(CamelModel):
    object_id_accountable_party: str
    quality_control_method: str = "onbekend"  # Beoordelingsprocedure
    groundwater_monitoring_nets: list[str] = []
    gmw_bro_id: str
    tube_number: str | int
    field_research: FieldResearch
    laboratory_analyses: list[LaboratoryAnalysis] = []


class GLDStartregistration(CamelModel):
    object_id_accountable_party: str | None = None
    groundwater_monitoring_nets: list[str] = []
    gmw_bro_id: str
    tube_number: str | int


class TimeValuePair(CamelModel):
    time: str
    value: float | None = None
    status_quality_control: str = "onbekend"
    censor_reason: str | None = None
    censoring_limitvalue: float | None = None

    @field_validator("time", mode="before")
    def format_datetime(cls, value):
        if isinstance(value, datetime):
            return value.isoformat(sep="T", timespec="seconds")
        return value

    @field_validator("value", "censoring_limitvalue", mode="before")
    def parse_comma_decimal(cls, value):
        """Convert strings like '1,32' or '-0,5' into floats."""
        if isinstance(value, str):
            value = value.strip()
            if value == "" or value.lower() == "null":
                return None
            # Replace comma with dot if needed
            value = value.replace(",", ".")
            try:
                return float(value)
            except ValueError:
                raise ValueError(f"Invalid numeric value: {value!r}")
        return value


class GLDAddition(CamelModel):
    date: str | None = None
    observation_id: str | None = None
    observation_process_id: str | None = None
    measurement_timeseries_id: str | None = None
    validation_status: str | None = None
    investigator_kvk: str
    observation_type: str
    evaluation_procedure: str | None
    measurement_instrument_type: str | None
    process_reference: str | None
    air_pressure_compensation_type: str | None = None
    begin_position: str
    end_position: str
    result_time: str | None = None
    time_value_pairs: list[TimeValuePair]

    # New
    repeat_procedure: bool = False  # Indicates if the observation_process_id alone should be used as a repeat.

    @model_validator(mode="before")
    def generate_missing_ids(cls, data):
        if isinstance(data, dict):
            if not data.get("observation_id"):
                data["observation_id"] = f"_{uuid.uuid4()}"

            if not data.get("observation_process_id"):
                data["observation_process_id"] = f"_{uuid.uuid4()}"

            if not data.get("measurement_timeseries_id"):
                data["measurement_timeseries_id"] = f"_{uuid.uuid4()}"

            # Handle validation status
            if data.get("observation_type") == "reguliereMeting" and not data.get(
                "validation_status"
            ):
                data["validation_status"] = "onbekend"
            elif data.get("observation_type") == "controlemeting":
                data["validation_status"] = None

        return data

    @model_validator(mode="after")
    def correct_air_pressure_compensation_type(self):
        if self.measurement_instrument_type not in ["druksensor", "stereoDruksensor"]:
            self.air_pressure_compensation_type = None

        if self.air_pressure_compensation_type in ["", "None"]:
            self.air_pressure_compensation_type = None

        return self


class GLDClosure(CamelModel):
    # No data required for the model
    pass


class FRDStartRegistration(CamelModel):
    object_id_accountable_party: str | None = None
    groundwater_monitoring_nets: list[str] = []
    gmw_bro_id: str
    tube_number: int


class MeasurementConfiguration(CamelModel):
    measurement_configuration_id: str
    measurement_e1_cable_number: int
    measurement_e1_electrode_number: int
    measurement_e2_cable_number: int
    measurement_e2_electrode_number: int
    current_e1_cable_number: int
    current_e1_electrode_number: int
    current_e2_cable_number: int
    current_e2_electrode_number: int


class FRDGemMeasurementConfiguration(CamelModel):
    measurement_configurations: list[MeasurementConfiguration]


class FRDEmmInstrumentConfiguration(CamelModel):
    instrument_configuration_id: str
    relative_position_transmitter_coil: str | int
    relative_position_primary_receiver_coil: str | int
    secondary_receiver_coil_available: str
    relative_position_secondary_receiver_coil: str | int | None = None
    coil_frequency_known: str
    coil_frequency: int | None = None
    instrument_length: int


class FRDEmmMeasurement(CamelModel):
    measurement_date: date | str
    measurement_operator_kvk: str
    determination_procedure: str
    measurement_evaluation_procedure: str
    measurement_series_count: int
    measurement_series_values: str
    related_instrument_configuration_id: str
    calculation_operator_kvk: str
    calculation_evaluation_procedure: str
    calculation_count: int
    calculation_values: str


class GemMeasurement(CamelModel):
    value: float
    unit: str = "Ohm"
    configuration: str


class RelatedCalculatedApparentFormationResistance(CamelModel):
    calculation_operator_kvk: str
    evaluation_procedure: str
    element_count: int
    values: str


class FRDGemMeasurement(CamelModel):
    measurement_date: str | date
    measurement_operator_kvk: str
    determination_procedure: str
    evaluation_procedure: str
    measurements: list[GemMeasurement]
    related_calculated_apparent_formation_resistance: (
        RelatedCalculatedApparentFormationResistance | None
    ) = None


class FRDClosure(CamelModel):
    # No data required for the model
    pass


class UploadTask(BaseModel):
    bro_domain: BroDomainOptions
    project_number: str
    registration_type: RegistrationTypeOptions
    request_type: RequestTypeOptions
    sourcedocument_data: Any
    metadata: UploadTaskMetadata


### CPT
class RemovedLayer(CamelModel):
    sequence_number: int
    upper_boundary: float
    lower_boundary: float
    description: str


class AdditionalInvestigation(CamelModel):
    investigation_date: str
    conditions: str | None = None
    surface_description: str | None = None
    groundwater_level: float | None = None
    removed_layers: list[RemovedLayer] = Field(default_factory=list)


class ZeroLoadMeasurement(CamelModel):
    cone_resistance_before: float
    cone_resistance_after: float
    electrical_conductivity_before: float | None = None
    electrical_conductivity_after: float | None = None
    inclination_ew_before: float | None = None
    inclination_ew_after: float | None = None
    inclination_ns_before: float | None = None
    inclination_ns_after: float | None = None
    inclination_resultant_before: float | None = None
    inclination_resultant_after: float | None = None
    local_friction_before: float
    local_friction_after: float
    pore_pressure_u1_before: float | None = None
    pore_pressure_u1_after: float | None = None
    pore_pressure_u2_before: float | None = None
    pore_pressure_u2_after: float | None = None
    pore_pressure_u3_before: float | None = None
    pore_pressure_u3_after: float | None = None


class ConePenetrometer(CamelModel):
    description: str = "onbekend"
    cone_penetrometer_type: str
    cone_surface_area: float
    cone_diameter: float
    cone_surface_quotient: float
    cone_to_friction_sleeve_distance: float
    friction_sleeve_surface_area: float
    friction_sleeve_surface_quotient: float
    zero_load_measurement: ZeroLoadMeasurement


class Trajectory(CamelModel):
    predrilled_depth: float
    final_depth: float


class Parameters(CamelModel):
    penetration_length: str
    depth: str
    elapsed_time: str
    cone_resistance: str
    corrected_cone_resistance: str
    net_cone_resistance: str
    magnetic_field_strength_x: str
    magnetic_field_strength_y: str
    magnetic_field_strength_z: str
    magnetic_field_strength_total: str
    electrical_conductivity: str
    inclination_ew: str
    inclination_ns: str
    inclination_x: str
    inclination_y: str
    inclination_resultant: str
    magnetic_inclination: str
    magnetic_declination: str
    local_friction: str
    pore_ratio: str
    temperature: str
    pore_pressure_u1: str
    pore_pressure_u2: str
    pore_pressure_u3: str
    friction_ratio: str


class Procedure(CamelModel):
    interruption_processing_performed: str
    expert_correction_performed: str
    signal_processing_performed: str


class ConePenetrationTestResult(CamelModel):
    """Represents the parsed CPT test result values"""

    values: str  # Comma-separated values as string
    element_count: int


class DissipationTestResult(CamelModel):
    """Represents the parsed dissipation test result values"""

    values: str  # Comma-separated values as string
    element_count: int


class DissipationTest(CamelModel):
    result_time: str | None = None
    procedure: str | None = None
    observed_property: str | None = None
    feature_of_interest: str | None = None
    phenomenon_time: str  # ISO-8601 datetime
    penetration_length: float
    dissipation_test_result: DissipationTestResult


class ConePenetrometerSurvey(CamelModel):
    dissipation_test_performed: str
    final_processing_date: str
    cpt_method: str
    quality_class: str
    stop_criterion: str
    sensor_azimuth: float | None = None
    trajectory: Trajectory
    cone_penetrometer: ConePenetrometer
    cone_penetration_test_result: ConePenetrationTestResult
    dissipation_tests: list[DissipationTest] = Field(default_factory=list)
    procedure: Procedure
    parameters: Parameters
    phenomenon_time: str  # ISO-8601 datetime


class CPT(CamelModel):
    object_id_accountable_party: str
    delivery_context: str
    survey_purpose: str
    research_report_date: str
    cpt_standard: str
    additional_investigation_performed: str
    research_operator: str | None = None
    delivered_location: str  # Location coordinates as string
    horizontal_positioning_date: str
    horizontal_positioning_method: str
    horizontal_positioning_operator: str | None = None
    local_vertical_reference_point: str
    offset: float
    water_depth: float | None = None
    vertical_datum: str
    vertical_positioning_date: str
    vertical_positioning_method: str
    vertical_positioning_operator: str | None = None
    additional_investigation: AdditionalInvestigation | None = None
    cone_penetrometer_survey: ConePenetrometerSurvey


### BHR / SFR models

# ---------------------------------------------------------------------------
# Shared location / vertical-position helpers (used by BHR_P, BHR_GT, SFR)
# ---------------------------------------------------------------------------


class BHRDeliveredLocation(CamelModel):
    """Delivered location for BHR / SFR registrations."""

    location: str  # Space-separated coordinates: "x y"
    horizontal_positioning_date: str
    horizontal_positioning_method: str
    horizontal_positioning_operator: str | None = None


class BHRDeliveredVerticalPosition(CamelModel):
    """Delivered vertical position for BHR / SFR registrations."""

    local_vertical_reference_point: str
    offset: float | None = None
    water_depth: float | None = None
    vertical_datum: str
    vertical_positioning_date: str
    vertical_positioning_method: str
    vertical_positioning_operator: str | None = None


# ---------------------------------------------------------------------------
# BHR_P
# ---------------------------------------------------------------------------


class BHRPBoredInterval(CamelModel):
    begin_depth: float
    end_depth: float


class BHRPBoringProcedure(CamelModel):
    boring_standard: str


class BHRPBoringTool(CamelModel):
    boring_tool_type: str
    boring_tool_diameter: float
    bored_intervals: list[BHRPBoredInterval] = Field(default_factory=list)


class BHRPBoring(CamelModel):
    boring_start_date: str
    boring_end_date: str
    casing_used: str
    flushing_medium: str
    stop_criterion: str
    trajectory_removed: str
    boring_procedure: BHRPBoringProcedure
    bored_trajectory: BHRPBoredInterval
    boring_tools: list[BHRPBoringTool] = Field(min_length=1)


class BHRPFineFractionDistribution(CamelModel):
    clay_content: float
    silt_content: float
    sand_content: float


class BHRPFractionDistribution(CamelModel):
    gravel_content: float
    shell_matter_content: float
    organic_matter_content: float
    fine_fraction_content: float
    fine_fraction_distribution: BHRPFineFractionDistribution | None = None


class BHRPSoilType(CamelModel):
    standard_soil_name: str
    soil_type_loam_based: str
    pedological_soil_name: str | None = None
    organic_matter_class: str
    sand_median: float | None = None
    carbonate_class: str
    contains_gravel: str
    contains_shell_matter: str
    fraction_distribution: BHRPFractionDistribution | None = None


class BHRPSoilClassificationFeatureBottom(CamelModel):
    feature: str
    begin_depth: float | None = None


class BHRPSoilClassification(CamelModel):
    code_group: str
    classification_code: str
    feature_top: str | None = None
    soil_class: str
    texture_class: str | None = None
    reworking_class: str
    groundwater_table_class: str
    feature_site: str
    feature_bottoms: list[BHRPSoilClassificationFeatureBottom] = Field(
        default_factory=list
    )


class BHRPLayerComponent(CamelModel):
    volume_percentage: float | None = None
    depositional_characteristic: str | None = None
    horizon_code: str | None = None
    saturated_permeability: float | None = None
    soil_type: BHRPSoilType | None = None


class BHRPSoilLayer(CamelModel):
    upper_boundary: float
    lower_boundary: float
    anthropogenic: str
    number_of_layer_components: int = 1
    layer_components: list[BHRPLayerComponent] = Field(default_factory=list)


class BHRPBoreholeSampleDescription(CamelModel):
    phenomenon_time: str
    sample_quality: str
    root_penetrable_depth_reached: str
    soil_layers: list[BHRPSoilLayer] = Field(default_factory=list)
    description_method: str
    description_location: str
    fraction_distribution_determined: str
    lower_boundary_sand_fraction: str
    soil_classification: BHRPSoilClassification | None = None


class BHRP(CamelModel):
    """BHR_P (Bodemkundige Horizon Registratie Pedologie) registration."""

    object_id_accountable_party: str
    delivery_context: str
    survey_purpose: str
    discipline: str
    research_report_date: str
    site_characteristic_determined: str
    litter_layer_investigated: str
    delivered_location: BHRDeliveredLocation
    delivered_vertical_position: BHRDeliveredVerticalPosition
    boring: BHRPBoring
    borehole_sample_description: BHRPBoreholeSampleDescription | None = None


# ---------------------------------------------------------------------------
# BHR_G  (no example XML available — stub kept)
# ---------------------------------------------------------------------------


class BHRG(CamelModel):
    """BHR_G stub — no example XML provided. Template not yet implemented."""

    object_id_accountable_party: str


# ---------------------------------------------------------------------------
# BHR_GT_CompleteReport_V1
# ---------------------------------------------------------------------------


class BHRGTBoredInterval(CamelModel):
    begin_depth: float
    end_depth: float
    boring_technique: str
    bored_diameter: float


class BHRGTBoringVelocity(CamelModel):
    elapsed_time: float
    depth: float


class BHRGTCoreRecovery(CamelModel):
    total_core_recovery: float
    solid_core_recovery: float
    rock_quality_designation: float
    field_determined: str


class BHRGTSampler(CamelModel):
    sampler_type: str
    cutting_shoe_inside_diameter: float | None = None
    cutting_shoe_outside_diameter: float | None = None
    lubrication_fluid_used: str | None = None
    piston_present: str | None = None
    right_angled_cutting_shoe: str | None = None
    sample_container_diameter: float | None = None
    sample_container_length: float | None = None
    stocking_used: str | None = None
    taper_angle: float | None = None
    core_catcher_present: str | None = None


class BHRGTSampledInterval(CamelModel):
    begin_depth: float
    end_depth: float
    pre_treatment: str
    sampling_method: str
    sampling_quality: str
    sampler: BHRGTSampler | None = None
    core_recovery: BHRGTCoreRecovery | None = None


class BHRGTContaminatedInterval(CamelModel):
    begin_depth: float
    end_depth: float


class BHRGTCompletedInterval(CamelModel):
    begin_depth: float
    end_depth: float
    permanent_casing_present: str
    backfill_material: str | None = None
    backfill_material_certified: str | None = None


class BHRGTGrainshape(CamelModel):
    size_fraction: str
    angularity: str
    sphericity: str
    roughness: str | None = None


class BHRGTSoil(CamelModel):
    geotechnical_soil_name: str | None = None
    soil_name_nen5104: str | None = None
    gravel_content_class_nen5104: str | None = None
    organic_matter_content_class_nen5104: str | None = None
    tertiary_constituents: list[str] = Field(default_factory=list)
    colour: str | None = None
    mottled: str | None = None
    interbedding: str | None = None
    dispersed_inhomogeneity: list[str] = Field(default_factory=list)
    carbonate_content_class: str | None = None
    organic_matter_content_class: str | None = None
    cross_bedding: str | None = None
    graded_bedding: str | None = None
    mixed: str | None = None
    mixing_type: str | None = None
    gravel_median_class: str | None = None
    fine_gravel_content_class: str | None = None
    medium_coarse_gravel_content_class: str | None = None
    very_coarse_gravel_content_class: str | None = None
    sand_median_class: str | None = None
    sand_sorting_nen5104: str | None = None
    peat_type: str | None = None
    organic_soil_texture: str | None = None
    fine_soil_consistency: str | None = None
    organic_soil_consistency: str | None = None
    peat_tensile_strength: str | None = None
    geotechnical_depositional_characteristic: str | None = None
    depositional_age: str | None = None
    grainshape: BHRGTGrainshape | None = None


class BHRGTWeatheringDegree(CamelModel):
    discolouration: str
    disintegration: str
    decomposition: str


class BHRGTRock(CamelModel):
    rock_type: str
    cement_type: str
    colour: str
    tertiary_rock_constituents: list[str] = Field(default_factory=list)
    interbedding: str | None = None
    dispersed_inhomogeneity: list[str] = Field(default_factory=list)
    carbonate_content_class: str
    cross_bedding: str | None = None
    graded_bedding: str | None = None
    voids_present: str | None = None
    void_distribution: str | None = None
    stability: str | None = None
    strength_class: str
    weathered: str | None = None
    weathering_degree: BHRGTWeatheringDegree | None = None


class BHRGTPostSedimentaryDiscontinuity(CamelModel):
    begin_depth: float
    end_depth: float
    in_rock: str
    discontinuity_type: str | None = None
    composite_discontinuity: str | None = None
    spacing: float | None = None
    smooth: str | None = None
    aperture_class: str | None = None
    infill_material: str | None = None


class BHRGTBoring(CamelModel):
    boring_start_date: str
    boring_end_date: str
    boring_operator: str | None = None
    preparation: str
    trajectory_excavated: str
    rock_reached: str
    boring_procedures: list[str] = Field(min_length=1)
    final_depth_boring: float
    stop_criterion: str
    sampling_procedure: str
    final_depth_sampling: float
    subsurface_contaminated: str
    borehole_completed: str
    bored_intervals: list[BHRGTBoredInterval] = Field(min_length=1)
    boring_velocities: list[BHRGTBoringVelocity] = Field(default_factory=list)
    sampled_intervals: list[BHRGTSampledInterval] = Field(min_length=1)
    contaminated_intervals: list[BHRGTContaminatedInterval] = Field(
        default_factory=list
    )
    completed_intervals: list[BHRGTCompletedInterval] = Field(default_factory=list)


class BHRGTNotDescribedInterval(CamelModel):
    begin_depth: float
    end_depth: float
    no_description_reason: str


class BHRGTLayer(CamelModel):
    upper_boundary: float
    upper_boundary_determination: str
    lower_boundary: float
    lower_boundary_determination: str
    anthropogenic: str
    activity_type: str | None = None
    special_material: str | None = None
    slant: str | None = None
    internal_structure_intact: str | None = None
    bedded: str | None = None
    composite_layer: str | None = None
    bedding: str | None = None
    soil: BHRGTSoil | None = None
    rock: BHRGTRock | None = None


class BHRGTDescriptiveBoreholeLog(CamelModel):
    description_quality: str
    continuously_sampled: str
    description_location: str
    described_material: str
    sample_moistness: str | None = None
    borehole_log_checked: str | None = None
    mean_highest_groundwater_level: float | None = None
    mean_lowest_groundwater_level: float | None = None
    layers: list[BHRGTLayer] = Field(default_factory=list)
    not_described_intervals: list[BHRGTNotDescribedInterval] = Field(
        default_factory=list
    )
    post_sedimentary_discontinuities: list[BHRGTPostSedimentaryDiscontinuity] = Field(
        default_factory=list
    )


class BHRGTBoreholeSampleDescription(CamelModel):
    description_report_date: str
    description_procedures: list[str] = Field(min_length=1, max_length=2)
    description_operator: str | None = None
    descriptive_borehole_logs: list[BHRGTDescriptiveBoreholeLog] = Field(
        default_factory=list
    )


class BHRGTInvestigatedInterval(CamelModel):
    begin_depth: float
    end_depth: float
    sample_quality: str
    analysis_type: str
    water_content_determined: str
    organic_matter_content_determined: str
    carbonate_content_determined: str
    volumetric_mass_density_determined: str
    volumetric_mass_density_solids_determined: str
    described: str


class BHRGTBoreholeSampleAnalysis(CamelModel):
    analysis_report_date: str
    analysis_procedure: str
    analysis_operator: str | None = None
    investigated_intervals: list[BHRGTInvestigatedInterval] = Field(
        default_factory=list
    )


class BHRGTSiteCharacteristic(CamelModel):
    soil_use: str | None = None
    position_on_ground_body: str | None = None
    temporary_change: str | None = None


class BHRGTCompleteReportV1(CamelModel):
    """BHR_GT_CompleteReport_V1 (Bodemkundige Horizon Registratie Geotechniek)."""

    object_id_accountable_party: str
    delivery_context: str
    survey_purpose: str
    discipline: str
    survey_procedure: str
    research_operator: str | None = None
    site_characteristic_determined: str
    delivered_location: BHRDeliveredLocation
    delivered_vertical_position: BHRDeliveredVerticalPosition
    boring: BHRGTBoring
    borehole_sample_description: BHRGTBoreholeSampleDescription | None = None
    borehole_sample_analysis: BHRGTBoreholeSampleAnalysis | None = None
    site_characteristic: BHRGTSiteCharacteristic | None = None
    research_report_date: str


# ---------------------------------------------------------------------------
# SFR_CompleteReport_V1
# ---------------------------------------------------------------------------


class SFRSoilUncovering(CamelModel):
    end_depth_soil_face: float
    soil_face_orientation: float | None = None
    outcrop_type: str
    stop_criterion: str | None = None
    pit_refilled: str | None = None


class SFRSiteCharacteristic(CamelModel):
    soil_use: str
    artificial_drainage: str
    position_on_ground_body: str
    surface_level_shifted: str
    traces_of_churning_present: str
    mean_highest_groundwater_table: float | None = None
    mean_lowest_groundwater_table: float | None = None
    hydrological_setting: str | None = None
    landscape_element: str | None = None
    vegetation_type: str | None = None


class SFRLitterLayer(CamelModel):
    upper_boundary: float
    lower_boundary: float
    upper_boundary_determination: str
    lower_boundary_determination: str
    lower_boundary_shape: str
    layer_discontinuous: str
    horizon_code: str
    litter_type: str
    estimated_organic_matter_content: float


class SFRSpecialFeatureBottom(CamelModel):
    special_feature: str
    begin_depth: float | None = None


class SFRSoilClassification(CamelModel):
    code_group: str
    classification_code: str
    special_feature_top: str | None = None
    soil_class: str
    texture_class: str | None = None
    reworking_class: str
    groundwater_table_class: str
    anomalous_groundwater_regime: str | None = None
    special_feature_site: str
    special_feature_bottoms: list[SFRSpecialFeatureBottom] = Field(default_factory=list)


class SFRHomogeneousMaterial(CamelModel):
    special_material: str | None = None
    horizon_code: str | None = None
    rock_type: str | None = None
    depositional_characteristic: str | None = None
    estimated_saturated_permeability: float | None = None
    soil: dict[str, Any] | None = None


class SFRSoilLayer(CamelModel):
    upper_boundary: float
    lower_boundary: float
    upper_boundary_determination: str
    lower_boundary_determination: str
    lower_boundary_shape: str
    layer_discontinuous: str
    anthropogenic: str
    slant: str
    mixed: str | None = None
    inverted: str | None = None
    soil_life: list[str] = Field(default_factory=list)
    rooted: str | None = None
    roots_evenly_distributed: str | None = None
    root_abundance_class: str | None = None
    special_material: str | None = None
    homogeneous_material: SFRHomogeneousMaterial | None = None
    layer_components: list[dict[str, Any]] = Field(default_factory=list)


class SFRSoilProfile(CamelModel):
    description_quality: str
    rootable_depth_reached: str
    mean_highest_groundwater_level_reached: str
    horizon_repetition: str
    upper_boundary_shape: str | None = None
    sequence_disturbed: str
    compaction_present: str
    rootable_depth: float | None = None
    mean_highest_groundwater_level: float | None = None
    mean_lowest_groundwater_level: float | None = None
    local_phenomena: list[str] = Field(min_length=1)
    litter_layers: list[SFRLitterLayer] = Field(default_factory=list)
    soil_layers: list[SFRSoilLayer] = Field(min_length=1)


class SFRSoilFaceDescription(CamelModel):
    description_report_date: str
    description_procedure: str
    described_width: float | None = None
    artificially_humidified: str
    description_operator: str | None = None
    fraction_distribution_determined: str
    lower_boundary_sand_fraction: str
    soil_profile: SFRSoilProfile
    soil_classification: SFRSoilClassification


class SFRCompleteReportV1(CamelModel):
    """SFR_CompleteReport_V1 (Soil Face Registration)."""

    object_id_accountable_party: str
    delivery_context: str
    survey_purpose: str
    discipline: str
    fieldwork_date: str
    research_operator: str | None = None
    litter_layer_investigated: str
    delivered_location: BHRDeliveredLocation
    delivered_vertical_position: BHRDeliveredVerticalPosition
    soil_uncovering: SFRSoilUncovering
    site_characteristic: SFRSiteCharacteristic
    soil_face_description: SFRSoilFaceDescription
    research_report_date: str


class SAD(CamelModel):
    report_date: str | None = None
    delivery_context: str
    object_id_accountable_party: str
    feature_collection: str


class SLDCompleteReport(CamelModel):
    object_id_accountable_party: str | None = None
    delivery_context: str
    feature_collection: str


class SLDStartReport(SLDCompleteReport):
    pass


class SLDChangeSoilLocationData(CamelModel):
    event_date: str
    feature_collection: str


class SLDNewDecision(SLDChangeSoilLocationData):
    pass


class SLDSoilLocationFinalisation(CamelModel):
    event_date: str


# Updated DesignLoop class
class DesignLoop(CamelModel):
    """Design loop information for installations"""

    gml_id: str = Field(default_factory=lambda: f"_{uuid.uuid4()}")
    design_loop_id: str
    design_loop_pos: str  # Position coordinates for LineString geometry

    loop_type: DesignLoopTypeOptions | None = None  # Added: soil loop type\

    geometry_type: Literal["Point", "LineString"] = "Point"  # Type of geometry

    @field_validator("gml_id", mode="before")
    def generate_gml_id(cls, v):
        if v is None or v == "":
            return f"_{uuid.uuid4()}"
        return v


# Updated DesignScreen class
class DesignScreen(CamelModel):
    """Design screen information for a well"""

    screen_type: FilterTypeOptions
    design_screen_top: float  # meters
    design_screen_bottom: float | None = (
        None  # meters (mandatory if screenType is verticaal)
    )


# Updated DesignWell class
class DesignWell(CamelModel):
    """Design well within an installation"""

    gml_id: str = Field(default_factory=lambda: f"_{uuid.uuid4()}")
    design_well_id: str
    well_functions: list[WellFunctionOptions] = Field(min_length=1)
    height: float  # meters

    well_pos: str  # Position coordinates
    geometry_publicly_available: PubliclyAvailableOptions = None

    maximum_well_depth: float | None = None  # meters
    maximum_well_depth_publicly_available: PubliclyAvailableOptions = None

    maximum_well_capacity: float | None = None  # m3/h
    relative_temperature: RelativeTemperatureOptions | None = None

    design_screen: DesignScreen | None = None
    design_screen_publicly_available: PubliclyAvailableOptions = None

    @field_validator("gml_id", mode="before")
    def generate_gml_id(cls, v):
        if v is None or v == "":
            return f"_{uuid.uuid4()}"
        return v


class DesignSurfaceInfiltration(CamelModel):
    """Design surface infiltration information for installations"""

    gml_id: str = Field(default_factory=lambda: f"_{uuid.uuid4()}")
    design_surface_infiltration_id: str
    design_surface_infiltration_pos: str  # Position coordinates for Polygon geometry
    geometry_publicly_available: PubliclyAvailableOptions = None

    @field_validator("gml_id", mode="before")
    @classmethod
    def generate_gml_id(cls, v):
        if v is None or v == "":
            return f"_{uuid.uuid4()}"
        return v


class EnergyCharacteristics(CamelModel):
    """
    Energy characteristics for a ground-source heat pump installation.
    Maps to «Gegevensgroeptype» Energiekenmerken.
    """

    # energie koude per jaar
    energy_cold: int | None = Field(
        default=None,
        description="energie koude per jaar",
    )

    # energie warmte per jaar
    energy_warm: int | None = Field(
        default=None,
        description="energie warmte per jaar",
    )

    # maximale infiltratietemperatuur warm
    maximum_infiltration_temperature_warm: float | None = Field(
        default=None,
        description="maximale infiltratietemperatuur warm",
    )

    # jaargemiddelde infiltratietemperatuur koud [0..1]
    average_infiltration_temperature_cold: float | None = Field(
        default=None,
        description="jaargemiddelde infiltratietemperatuur koud",
    )

    # jaargemiddelde infiltratietemperatuur warm [0..1]
    average_infiltration_temperature_warm: float | None = Field(
        default=None,
        description="jaargemiddelde infiltratietemperatuur warm",
    )

    # bodemzijdig vermogen koud [0..1]
    power_cold: float | None = Field(
        default=None,
        description="bodemzijdig vermogen koud",
    )

    # bodemzijdig vermogen warm [0..1]
    power_warm: float | None = Field(
        default=None,
        description="bodemzijdig vermogen warm",
    )

    # bodemzijdig vermogen [0..1]
    power: float | None = Field(
        default=None,
        description="bodemzijdig vermogen",
    )

    # gemiddeld jaarvolume koud [0..1]
    average_cold_water: int | None = Field(
        default=None,
        description="gemiddeld jaarvolume koud (m3)",
    )

    # gemiddeld jaarvolume warm [0..1]
    average_warm_water: int | None = Field(
        default=None,
        description="gemiddeld jaarvolume warm (m3)",
    )

    # maximaal jaarvolume koud [0..1]
    maximum_year_quantity_cold: int | None = Field(
        default=None,
        description="maximaal jaarvolume koud (m3)",
    )

    # maximaal jaarvolume warm [0..1]
    maximum_year_quantity_warm: int | None = Field(
        default=None,
        description="maximaal jaarvolume warm (m3)",
    )


# Updated DesignInstallation class
class DesignInstallation(CamelModel):
    """Design installation containing wells"""

    gml_id: str = Field(default_factory=lambda: f"_{uuid.uuid4()}")
    design_installation_id: str
    installation_function: InstallationFunctionOptions = "onttrekking"
    design_installation_pos: str  # Position coordinates
    licensed_quantities: list["LicensedQuantity"] = []
    energy_characteristics: EnergyCharacteristics | None = None  # For energy systems
    design_loops: list[DesignLoop] = []
    design_surface_infiltrations: list[DesignSurfaceInfiltration] = []
    design_wells: list[DesignWell] = []

    @field_validator("gml_id", mode="before")
    @classmethod
    def generate_gml_id(cls, v):
        if v is None or v == "":
            return f"_{uuid.uuid4()}"
        return v

    # Add validator, if installation_function in 'openBodemenergiesysteem' or 'geslotenBodemenergiesysteem', then energy_characteristics must be provided
    @field_validator("energy_characteristics", mode="before")
    @classmethod
    def validate_energy_characteristics(cls, v, info: ValidationInfo):
        installation_function = info.data.get("installation_function")
        if (
            installation_function
            in ["openBodemenergiesysteem", "geslotenBodemenergiesysteem"]
            and v is None
        ):
            raise ValueError(
                "energy_characteristics must be provided when installation_function is 'openBodemenergiesysteem' or 'geslotenBodemenergiesysteem'"
            )
        return v


# Updated LicensedQuantity class
class LicensedQuantity(CamelModel):
    """Licensed quantity information"""

    licensed_in_out: DisplacementDirectionOptions

    maximum_per_hour: int | None = None
    maximum_per_day: int | None = None
    maximum_per_month: int | None = None
    maximum_per_quarter: int | None = None
    maximum_per_year: int | None = None


# Updated GUFStartRegistration class
class GUFStartRegistration(CamelModel):
    """Source document data for GUF_StartRegistration"""

    object_id_accountable_party: str
    delivery_context: GUFDeliveryContextOptions
    start_time: str = Field(
        ...,
        description="Can be YYYY-MM-DD (10 chars), YYYY-MM (7 chars), or YYYY (4 chars)",
    )
    licence_gml_id: str = Field(default_factory=lambda: f"_{uuid.uuid4()}")
    identification_licence: str
    legal_type: LegalTypeOptions
    primary_usage_type: UsageTypeOptions
    secondary_usage_types: list[UsageTypeOptions] = []
    human_consumption: IndicationYesNoOptions
    licensed_quantities: list[LicensedQuantity] = []
    design_installations: list[DesignInstallation] = []

    @field_validator("licence_gml_id", mode="before")
    @classmethod
    def generate_licence_gml_id(cls, v):
        if not v:
            return f"_{uuid.uuid4()}"
        return v


# Updated GUFNewLicence class
class GUFNewLicence(CamelModel):
    """Source document data for GUF_NewLicence"""

    licence_gml_id: str = Field(default_factory=lambda: f"_{uuid.uuid4()}")
    identification_licence: str
    legal_type: LegalTypeOptions
    primary_usage_type: UsageTypeOptions
    secondary_usage_types: list[UsageTypeOptions] = []
    human_consumption: IndicationYesNoOptions
    licensed_quantities: list[LicensedQuantity] = []
    start_time: str = Field(
        ...,
        description="Can be YYYY-MM-DD (10 chars), YYYY-MM (7 chars), or YYYY (4 chars)",
    )
    design_installations: list[DesignInstallation] = []

    @field_validator("licence_gml_id", mode="before")
    @classmethod
    def generate_licence_gml_id(cls, v):
        if v is None or v == "":
            return f"_{uuid.uuid4()}"
        return v


# Updated RealisedLoop class
class RealisedLoop(CamelModel):
    """Realised loop information for installations"""

    gml_id: str = Field(default_factory=lambda: f"_{uuid.uuid4()}")
    realised_loop_id: str
    end_depth_bottom: float  # meters
    realised_loop_pos: str | None = None  # Position coordinates for Point geometry
    segments: str | None = None  # For Curve geometry
    geometry_type: Literal["Point", "Curve"] = "Point"
    loop_type: DesignLoopTypeOptions | None = None  # Added: soil loop type

    @field_validator("gml_id", mode="before")
    @classmethod
    def generate_gml_id(cls, v):
        if v is None or v == "":
            return f"_{uuid.uuid4()}"
        return v


class RealisedScreenChanges(CamelModel):
    realised_screen_id: str
    top_screen_depth: float  # meters


# Updated GUFHeight class
class GUFHeight(CamelModel):
    """Source document data for GUF_Height"""

    realised_well_id: str
    height: float  # meters
    well_depth: float | None = None
    start_validity: str = Field(
        ...,
        description="Can be YYYY-MM-DD (10 chars), YYYY-MM (7 chars), or YYYY (4 chars)",
    )
    realised_screens: list[RealisedScreenChanges] = []


# Updated RealisedScreen class
class RealisedScreen(CamelModel):
    """Realised screen information for wells"""

    gml_id: str = Field(default_factory=lambda: f"_{uuid.uuid4()}")
    realised_screen_id: str
    screen_type: FilterTypeOptions
    top_screen_depth: float  # meters
    length: float  # meters
    realised_screen_pos: str | None = None  # For Point geometry
    segments: str | None = None  # For Curve geometry
    geometry_type: Literal["Point", "Curve"] = "Point"
    geometry_publicly_available: PubliclyAvailableOptions = None

    @field_validator("gml_id", mode="before")
    @classmethod
    def handle_empty_gml_id(cls, v):
        return v if v is not None and v != "" else f"_{uuid.uuid4()}"


# Updated RealisedWell class
class RealisedWell(CamelModel):
    """Realised well information"""

    gml_id: str = Field(default_factory=lambda: f"_{uuid.uuid4()}")
    realised_well_id: str
    well_functions: list[WellFunctionOptions] = Field(min_length=1, max_length=2)
    height: float  # meters
    well_depth: float  # meters
    wellPos: str
    geometry_publicly_available: PubliclyAvailableOptions = None
    relative_temperature: RelativeTemperatureOptions | None = None
    validity: str | None = None  # Not allowed in ExpandRealisedInstallation
    lifespan: str | None = None  # Not allowed in ExpandRealisedInstallation
    realised_screens: list[RealisedScreen] = []

    @field_validator("gml_id", mode="before")
    @classmethod
    def handle_empty_gml_id(cls, v):
        return v if v is not None and v != "" else f"_{uuid.uuid4()}"


class RealisedSurfaceInfiltration(CamelModel):
    """Realised surface infiltration information for installations"""

    gml_id: str = Field(default_factory=lambda: f"_{uuid.uuid4()}")
    realised_surface_infiltration_id: str
    realised_surface_infiltration_pos: str  # Position coordinates for Polygon geometry
    geometry_publicly_available: PubliclyAvailableOptions = None

    @field_validator("gml_id", mode="before")
    @classmethod
    def generate_gml_id(cls, v):
        if v is None or v == "":
            return f"_{uuid.uuid4()}"
        return v


# Updated GUFAddRealisedInstallation class
class GUFAddRealisedInstallation(CamelModel):
    """Source document data for GUF_AddRealisedInstallation"""

    realised_installation_id: str
    installation_function: InstallationFunctionOptions
    realised_installation_pos: str | None = None  # Derived from the wells if empty
    start_time: str = Field(
        ...,
        description="Can be YYYY-MM-DD (10 chars), YYYY-MM (7 chars), or YYYY (4 chars)",
    )
    realised_loops: list[RealisedLoop] = []
    realised_surface_infiltrations: list[RealisedSurfaceInfiltration] = []
    realised_wells: list[RealisedWell] = []

    @model_validator(mode="after")
    def derive_installation_pos_from_wells(self):
        """Use the average position of the wells if no installation position is given."""
        if self.realised_installation_pos:
            return self
        if not self.realised_wells:
            raise ValueError(
                "realised_installation_pos is required when there are no realised_wells"
            )
        xs = [float(well.wellPos.split()[0]) for well in self.realised_wells]
        ys = [float(well.wellPos.split()[1]) for well in self.realised_wells]
        x = sum(xs) / len(xs)
        y = sum(ys) / len(ys)
        self.realised_installation_pos = f"{x:.3f} {y:.3f}"
        return self


# Updated GUFExpandRealisedInstallation class
class GUFExpandRealisedInstallation(CamelModel):
    """Source document data for GUF_ExpandRealisedInstallation"""

    realised_installation_id: str
    installation_function: InstallationFunctionOptions
    realised_installation_pos: str  # Position coordinates
    start_validity: str = Field(
        ...,
        description="Can be YYYY-MM-DD (10 chars), YYYY-MM (7 chars), or YYYY (4 chars)",
    )
    realised_loops: list[RealisedLoop] = []
    realised_surface_infiltrations: list[RealisedSurfaceInfiltration] = []
    realised_wells: list[RealisedWell] = []


# Updated RealisedInstallationFunction class
class RealisedInstallationFunction(CamelModel):
    realised_installation_id: str
    installation_function: InstallationFunctionOptions


# Updated GUFWellFunction class
class GUFWellFunction(CamelModel):
    """Source document data for GUF_WellFunction"""

    realised_well_id: str
    well_functions: list[WellFunctionOptions] = Field(min_length=1, max_length=2)
    relative_temperature: RelativeTemperatureOptions | None = None
    event_date: str = Field(
        ...,
        description="Can be YYYY-MM-DD (10 chars), YYYY-MM (7 chars), or YYYY (4 chars)",
    )
    realised_installation_function: RealisedInstallationFunction | None = None


class RealisedWellClosurePart(CamelModel):
    """Part of realised well for closure operations"""

    gml_id: str = Field(default_factory=lambda: f"_{uuid.uuid4()}")
    realised_well_id: str

    @field_validator("gml_id", mode="before")
    @classmethod
    def handle_empty_gml_id(cls, v):
        return v if v is not None and v != "" else f"_{uuid.uuid4()}"


class RealisedLoopClosurePart(CamelModel):
    """Part of realised well for closure operations"""

    gml_id: str = Field(default_factory=lambda: f"_{uuid.uuid4()}")
    realised_loop_id: str

    @field_validator("gml_id", mode="before")
    @classmethod
    def handle_empty_gml_id(cls, v):
        return v if v is not None and v != "" else f"_{uuid.uuid4()}"


class RealisedSurfaceInfiltrationClosurePart(CamelModel):
    """Part of realised well for closure operations"""

    gml_id: str = Field(default_factory=lambda: f"_{uuid.uuid4()}")
    infiltration_basin_id: str

    @field_validator("gml_id", mode="before")
    @classmethod
    def handle_empty_gml_id(cls, v):
        return v if v is not None and v != "" else f"_{uuid.uuid4()}"


# Updated GUFClosureRealisedPart class
class GUFClosureRealisedPart(CamelModel):
    """Source document data for GUF_ClosureRealisedPart"""

    realised_installation_id: str
    installation_function: InstallationFunctionOptions | None = None
    installation_pos: str | None = None
    end_time: str = Field(
        ...,
        description="Can be YYYY-MM-DD (10 chars), YYYY-MM (7 chars), or YYYY (4 chars)",
    )
    realised_wells: list[RealisedWellClosurePart] = []
    realised_loops: list[RealisedLoopClosurePart] = []
    realised_surface_infiltrations: list[RealisedSurfaceInfiltrationClosurePart] = []

    # Add validation, only one of realised_wells, realised_loops, or realised_surface_infiltrations can be non-empty
    @field_validator(
        "realised_wells",
        "realised_loops",
        "realised_surface_infiltrations",
        mode="after",
    )
    @classmethod
    def validate_only_one_non_empty(cls, v, info: ValidationInfo):
        non_empty_count = sum(
            1
            for field in [
                "realised_wells",
                "realised_loops",
                "realised_surface_infiltrations",
            ]
            if info.data.get(field)
        )
        if non_empty_count > 1:
            raise ValueError(
                "Only one of realised_wells, realised_loops, or realised_surface_infiltrations can be non-empty"
            )
        return v


class GUFClosure(CamelModel):
    """Source document data for GUF_Closure"""

    end_time: str = Field(
        ...,
        description="Can be YYYY-MM-DD (10 chars), YYYY-MM (7 chars), or YYYY (4 chars)",
    )


class GPDStartRegistration(CamelModel):
    object_id_accountable_party: str
    publicly_available: PubliclyAvailableOptions = (
        None  # Only registered for drinkwater
    )


class VolumeSeries(CamelModel):
    water_in_out: WaterInOutOptions
    volume: float  # in m3
    temperature: TemperatureOptions = None
    begin_date: str = Field(
        ...,
        description="YYYY-MM-DD",
    )
    end_date: str = Field(
        ...,
        description="YYYY-MM-DD",
    )


class GPDAddReport(CamelModel):
    report_id: str
    method: MethodOptions = "onbekend"
    volume_series: list[VolumeSeries]
    temperature_in: TemperatureOptions = None
    groundwater_usage_facility_bro_id: str  # BRO-ID of GUF
    realised_installation_id: str | None = None


class GPDEndRegistration(CamelModel):
    # Empty class as no data is needed
    pass
