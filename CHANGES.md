# Changelog for BROStar API

## 2.2 (unreleased)


- Nothing changed yet.


## 2.1 (2026-12-22)


-   Bugfix [Cleanup]: Added batching to avoid timeout during database requests
-   Bugfix [Migrations]: add migrations for bro-domains (UploadTask) and delivery context (GUF)


## 2.0 (2026-12-18)


-   Feature [CeleryBeat]: Now uses Celery Beat to reschedule stalled ImportTasks, also available for other scheduleable tasks.
-   Feature [CeleryBeat]: Schedule cleanup of uploadtasks older then 30 days if more then 1000 uploadtasks exist for an organisation.
-   Feature [SAD/SLD]: Add templates and datamodels for SAD and SLD.
-   Feature [BHR/CPT/SFR]: Add all templates and datamodels for BHR, CPT and SFR.
-   Feature [GMW]: A successful GMW_Removal automatically creates follow-up uploadtasks for what is still open on the well according to the public BRO (`gmw-relations`), also when it is not in BROSTAR: GLD_Closure and FRD_Closure per dossier, and GMN_MeasuringPointEndDate per measuring point. Only for objects of the organisation itself or of the deliveryAccountableParty of the removal. Existing tasks for the same object are skipped; the removal's log lists what was created, skipped, or belongs to another party (#244).
-   Feature [GMW]: Comparison endpoint `uploadtasks/gmw/<bro_id>/comparison/` that compares the current state of a well with the BRO and creates registrations or corrections for the differences.
-   Enhancement [Credentials]: Provide BRO-error message when trying to send a BRO-Upload with no tokens set
-   Enhancement [Credentials]: Provide BRO-error message when sending false tokens to the BRO
-   Enhancement [UploadTask]: Automatically append ` (n)` to the requestReference if the upload was already registered by the BRO.
-   Enhancement [UploadTask]: Register BRO-ID from metadata into bro_id field for searchability
-   Enhancement [GMW]: Comparison derives the cause of a new height: `tube_changed` gives Lengthening/Shortening (true) or PositionsMeasuring (false), a ground level change above 50 cm gives Shift. A missing positioning method is taken from the BRO.
-   Enhancement [UploadTask]: Automatically append ` (n)` to the requestReference if the upload was already registered by the BRO.
-   Enhancement [ImportTask]: Add current-id to process from stalled point.
-   Bugfix [ImportTask]: Add data_owner to FRD models, fix missing functions for GUF
-   Bugfix [UploadTask]: fix delivery check if no connection could be made.
-   Chore [Dependencies]: Bump nens-auth-client to address a deprecation warning.
-   Chore [Dependencies]: Bump pre-commit version
-   Chore [Files]: Cleanup unused files
-   Chore [UploadTask]: Capped GLDAddition MTVPs count to 10_000
-   Chore [upload_datamodels]: Fix two Pydantic deprecation warnings.
-   Chore [Docker]: Extend .dockerignore file.
-   Chore [Dependencies]: Address dependabot warnings by bumping packages.
-   Chore [DRF]: Fix UnorderedObjectListWarning.


BREAKING CHANGES:
-   Removed [GLD-Correction]: The GLD-Correction endpoint will no longer be supported. Due to little use and the large amounts of complexity it adds.
-   Removed [DuplicateCheck]: The old duplicate check option, without login, has been discontinued.


## 1.86 (2026-12-01)


-   Bugfix [Upload]: Add delivery logging and make more robust.
-   Enhancement [Status]: The retrieve status from BRO has been improved in logging and handling.


## 1.85 (2026-11-30)


-   Feature [GMN]: New endpoint `uploadtasks/gmn/<bro_id>/comparison/`. Send the complete GMN; without `confirm` it returns the actions needed, with `confirm=true` it creates GMN_MeasuringPoint, GMN_TubeReference and GMN_MeasuringPointEndDate uploadtasks.
-   Feature [Import/Upload]: Update BROSTAR to the Bronhouderportaal API v3. Using the new Oauth 2.0 authentication


-   Discontinued: Use of API v2 tokens within the profile, and the use of the API v2. From 1 januari 2027 the v2 API will no longer be functional / available.


## 1.84 (2026-11-26)


-   Enhancement [Queries]: Updated the way 'monitoring_tube' is used for GMN MonitoringPoint and FRD objects, for both the admin and API filters. Increasing performance.


## 1.83 (2026-11-23)


-   Bugfix [Templates]: Correct many templates in style and variable naming
-   Enhancement [Automation]: TubeLength determination only triggers on faulty first attempt.
            PDOK uses most recent state, cannot be used for inserts of old events.
-   Enhancement [Datamodels]: Add MoveData model, to add date_to_be_corrected to sourcedocument data
-   Bugfix [Templates]: GAR valuationMethod is also read from validationMethod; empty valuationMethod and analyticalTechnique now get a codeSpace (fixes XSD error on GAR corrections)
-   Bugfix [UploadTasks]: GAR samplingDateTime is rewritten to the BRO format in Dutch time (e.g. 1993-04-28T11:00:00.000Z becomes 1993-04-28T13:00:00+02:00); values already in the BRO format are kept
-   Bugfix [Import]: GAR import now keeps colours, reporting limits and values with a limit symbol
-   Bugfix [UploadTasks]: a successful GAR registration now creates the GAR object, linked to its monitoring tube
-   Enhancement [UploadTasks]: a successful GAR replace updates the GAR object in BROSTAR
-   Enhancement [GAR]: new field internal_id on GAR for the objectIdAccountableParty


## 1.82 (2026-11-11)


-   Bugfix [UploadTasks]: fix empty sourcedocument_data for GLDClosure, FRDClosure and GPDEndRegistration
-   Enhancement [Errors]: Update BRO-Event dynamic translation to include all GMW-Events


## 1.81 (2026-11-05)


-   Bugfix [Templates]: Improve FRD GEM Measurement templates.
-   Enhancement [Errors]: Translate BRO-errors to more human readable output.
-   Enhancement [UploadTasks]: auto-correction to insert for FRD messages
-   Enhancement [Corrections]: improve speed of corrections for GLD-measurements
-   Feature [BRO-Delivery]: Bump to Bronhouderportaal V3


## 1.80 (2026-10-29)


-   Feature [Corrections]: Add GLD correction endpoints to correct measurements or the procedure of an existing observation with a single request


## 1.79 (2026-10-27)


-   Bugfix [Templates]: Correct the order of the GMW-ElectrodeStatus template
-   Bugfix [Templates]: Finalize and improve GPD templates
-   Enhancement [Uploadtask]: Add state view for easy, low-usage polling of uploadtask status
-   Enhancement [HistoryView]: Add a view that shows all of the messages send for GMN and GMW


## 1.78 (2026-08-24)


-   Bugfix [GAR-Import]: Proces passed as tuple, now as instance
-   Chore [Type-Hinting]: Fix multiple incorrect type-hints
-   Chore [Dependencies]: Update versioning of dependencies
-   Rework [Swagger]: Move from drf-yasg to drf-spectacular


## 1.77 (2026-07-24)

-   Feat [UploadTasks]: Add the option to deliver XMLs based on files.
-   Feat [ObjectImport]: Made it possible to create individual imports through objectimporttasks
-   Feat [Invites]: Move to new nens-auth-client and adjust its template
-   Enhancement [ImportTasks]: Convert to celery tasks, for faster handling
-   Enhancement [GUF]: Correct GUF_Height Templates
-   Enhancement [GUF]: Correct GUF_ClosureRealisedPart Templates
-   Enhancement [GUF]: Correct GUF_StartRegistration Templates
-   Enhancement [GUF]: Correct GUF_NewLicence Templates
-   Enhancement [GUF]: Correct GUF_AddRealisedInstallation Templates
-   Enhancement [GUF]: Correct GUF_ExpandRealisedInstallation Templates
-   Enhancement [GUF]: Correct GUF_WellFunction Templates
-   Bugfix [Import]: The most recent tube top was shown within the GMW_Construction, instead of the original.
-   Bugfix [Upload]: improve NewLicence template
-   Bugfix [Datamodels]: correct designWell
-   Bugfix [Datamodels]: remove two unused items from GMN_MeasuringPointEndDate
-   QOL [Import]: Round to 2 digits for import progress


## 1.76 (2026-07-07)


-   Hotfix [Organisations]: limit users ability within the API surrounding organisations to prevent a user from one organisation from deleting other organisations. [Thanks to Ray Sabee @whitehatsecurity.nl]


## 1.75 (2026-06-18)


-   Hotfix [Import]: remove error logging on unavailable PDOK
-   Enhancement [Tasks]: import celery task setup


## 1.74 (2026-06-05)


-   Hotfix [Import]: toevoegen van -01-01 voor removal events waar enkel het jaar beschikbaar is


## 1.73 (2026-06-04)


-   Bugfix [Import]: improve and finalize GMW Removal import


## 1.72 (2026-06-04)


-   Enhancement [Admin]: Multiple new admin filters
-   Bugfix [GAR]: In the config was a spelling error
-   Bugfix [UploadModels]: In the GUF-DesignScreen was geometryPubliclyAvailable, this does not exist
-   Bugfix [Import]: correct Removal import
-   Bugfix [Validation]: Do not sent 500 on validation error, but return the error with a 400 response.


## 1.71 (2026-05-27)


-   Feat [GPD]: Add VolumesSeries API pages
-   Enhancement [UploadTask]: On succesful task also handle updates and deletes
-   Enhancement [UploadTask]: Better handling of leading or trailing whitespace
-   Enhancement [GPD]: Add filtering on Report and VolumeSeries API pages
-   Enhancement [GAR-Bulk]: Swapped matching style to use polars for faster handling
-   Rework [API]: Split utils into multiple files, as it became too large to properly handle
-   Bugfix [GPD]: Fix a minor bug in the AddReport template
-   Bugfix [GPD]: Correct method import to rertrieve text attribute
-   Bugfix [GAR-Bulk]: Improved handling and coupling of lab and field values



## 1.70 (2026-05-12)


-   Enhancement [Docs]: Update and improve all documentation pages
-   Bugfix [GMW]: relatedSurveys fixed in GMWConstruction model


## 1.69 (2026-05-05)


-   Enhancement [GAR]: Add all GAR models, including API pages, serializers and filters
-   Enhancement [FRD]: Add all FRD models, including API pages, serializers and filters
-   Enhancement [GAR]: Improve GAR-import to include all data, instead of just the main information of GAR
-   Enhancement [FRD]: Improve FRD-import to include all data, instead of just the main dossier.
-   Enhancement [UploadTasks]: Strip leading and trailing whitespace from values to make errors less likely.
-   Enhancement [ImportTasks]: Add monitoringtube fk to GLD, FRD and GAR.
-   Bugfix [GAR]: Correct the urls for the API of the GAR
-   Bugfix [GMN]: Correct Move MonitoringTube Request
-   Bugfix [GAR]: ObjectImport improved for multiple lab analyses
-   Bugfix [ImportTasks]: Correct pathways to fieldmeasurement value, and reporting limit


## 1.68 (2026-04-10)


-   Enhancement [GLD]: Allow for re-use of observatio-process-id


## 1.67 (2026-04-03)


-   Enhancement [GUF]: Improve GUF setup and templates
-   Enhancement [UploadTasks]: for GUF auto-create GmlIds
-   Bugfix [GMW-Import]: Update internal-id instead of match on internal id on import
-   Bugfix [GMW-Templates]: Correct GMW-Insertion templates
-   Bugfix [UploadTasks]: Keep uploadtasks in upload celery queue
-   Enhancement [GAR]: Allow for limiting symbol to be used in GAR-LabExcel


## 1.66 (2026-03-12)


-   Bugfix [Import]: do not try to import deregistered IDs
-   Bugfix [Import]: do not use int.bronhouderportaal.nl but demo.bronhouderportaal.nl
-   Enhancement [data-models]: use options more often
-   Enhancement [GeoJSON]: fix swagger
-   Enhancement [GMW]: add linked_gmn filter


## 1.65 (2026-03-12)


-   Bugfix [GMW]: Correct GMWConstruction Templates (v1.1)
-   Bugfix [GMW]: Correct GMWInsertion Templates (v1.1)
-   Feat [GMW]: Add GMWRemoval deletion template
-   Bugfix [General]: Correct correctionReason Templates
-   Bugfix [Signals]: Do not retrieve plain tube part for staging
-   Feat [GUF]: Initial templates and data models setup
-   Feat [GMW-View]: Add GeoJSON view with caching, for increased map loading speed
-   Bugfix [GMW]: Improve Construction and ElectrodeStatus Templates
-   Bugfix [GMW]: Fix ElectrodeStatus datamodel
-   Bugfix [GMW]: Fix move-templates of events
-   Bugfix [UploadTask]: Instead of 5 min retry, use backoff correctly
-   Enhancement [API]: Add BRO-ID icontain filters to all domains
-   Enhancement [BulkImport]: Added bulk-import option


## 1.64 (2026-02-22)


-   Enhancement [GMW]: Add icontains filtering for nit_gcode, well_code, bro_id and well_construction_date
-   Enhancemenet [UploadTasks]: Add icontains filtering for request_reference (metadata) and bro_id


## 1.63 (2026-02-11)


-   Bugfix: improve gmn-measuringpoints eventdate handling
-   Bugfix: improve GMN-Close delete template
-   Bugfix: GAR-template
-   Bugfix: GMW-creation

## To-Do:
-   Add fields to GMWConstruction: Survey, ScreenProtection, IsAbroad, GeometriePublic
-   Add GMW_SubsequentSurvey (registration, replace, move, insert, delete)
-   Add to api/upload_models.py (Change GMWConstruction, Add SubsequentSurvey)
-   Make correctionReason variable in all templates ({{ metadata.correctionReason }})


## 1.62 (2026-01-29)


-   Feature: add CPT uploadmodels and as a uploadtask
-   Feature: add base BHR
-   Feature: add base GUF and GPD
-   Bugfix: improve GAR-registration and correction to correctly handle none values


## 1.61 (2026-01-26)


-   Enhancement: check last BRO-import date to see if an import is required
-   Enhancement: deal with 429 HTTPErrors for GLD Observations
-   Enhancement: add kvk and count arguments to cleanup task
-   Enhancement: accept multiple date values for GMN-Bulk import
-   Enhancement: add rate-limiter for GLD-Observations
-   Enhancement: allow for easier addition of additional elements to GAR fieldwork,
                 by using aquocodes as headers and storing all other parameters in a CSV.
-   Feature: api/gmw/get/<str:gmw_id>/ endpoint with JSON for GMWConstruction and XML option
-   Feature: added bro_domains to organisations, this will later be used to configure the front-end
-   Database: added renewal_date to Organisation to add a reminder when the token has been deprecated
-   Bugfix: auto MeasuringPoint creation after uploadtask
-   Bugfix: do not include sourcedocs_data.fieldResearch.samplingOperator in template if there is no value


## 1.60 (2025-12-16)


-   Testing: completed GMW-serializer tests
-   Testing: completed GMW-filter tests
-   Testing: extent GMN-models tests
-   Testing: extent GMN-serializers tests
-   Testing: completed api-utils tests
-   Improve auto-creation of GMW on succesful upload (geo and tube)


## 1.59 (2025-12-01)

-   Added a function to update the request count of an organisation to match
    its completed tasks.
-   Check status view now also correctly updates the status
-   Added Chloride to fieldwork options
-   Bugfix: write errors to bro_errors instead of the log on check_status
-   Bugfix: GAR-correctionrequest template


## 1.58 (2025-11-28)

-   Test release

## 1.57 (2025-11-12)


-   Make internal-id for GMN, GMW, GLD and FRD Char(100) instead of Char(50)
-   Enhancement: auto-correct to insert on failed registration if that is the reasoning.


## 1.56 (2025-11-11)


-   Added additional guard rails for airpressurecompensation.
    Any measurement equipment other then sensors, will always have None.
-   Enhancement: automatic data-owner management


## 1.55 (2025-11-04)


-   Bugfix: instead of fixing the View, it should have been the bulk task.


## 1.54 (2025-11-04)


-   Bugfix: Also auto empty None on upload task creation for GLDAddition airPressureCompensation


## 1.53 (2025-11-04)


-   Enhancement: handle bro-error during a request to the REST-service
-   Bugfix: deal with empty strings or "None" in the GLDAddition model


## 1.52 (2025-11-03)


-   Docs: add FAQ section
-   Docs: add FRD section
-   Enhancement: adjust API UploadTasks GARs to minimize load
-   Enhancement: make GLD-delivery more robust by dealing with multiple CSV styles


## 1.51 (2025-10-27)

-   Add: template for insert GMN_MeasuringPointEndDate

## 1.50 (2025-10-27)

-   Bugfix: correct log waiting time
-   Move validation time to a max of 300 seconds as GMN_Start replace uses a long time at the BRO.
-   Enhancement: Only save relevant fields for improved performance.

## 1.49 (2025-10-21)

-   Do not log errors on creation

## 1.48 (2025-10-21)

-   BRO-Import: stabilize import function

## 1.47 (2025-10-21)

-   Temporarily continue delivery if 'dataleverancierschap' error

## 1.46 (2025-10-20)

-   Re-enable validation task

## 1.45 (2025-10-17)

-   Temporarily do not send to validation endpoint for BRO test.
-   Extend BRO-berichtenhulp

## 1.44 (2025-10-14)

-   Bugfix: change filters to repair redoc and swagger
-   Enhancement: improve berichten-hulp further

## 1.43 (2025-10-02)

-   Hotfix: utils tests

## 1.42 (2025-10-02)

-   Bugfix: correct stall by GMN-bulktask
-   Enhancement: added removed, registration_status to GMW creation
-   Enhancement: added handling of GMW_Removal (GMW)
-   Enhancement: added creation of Observations (GLD)
-   Enhancement: added creation of Measuringpoints (GMN)
-   Enhancement: better error handling for tasks
-   Enhancement: no longer report common exceptions to sentry
-   Feature: add base for message finder
-   Feature: add messenger-help to BROSTAR
-   Refactor: cleaned the old BRODelivery class which was unused
-   Refactor: rename duplicates to miscellaneous

## 1.41 (2025-09-23)

-   Bugfix: handle sentry errors.
-   Bugfix: handle more errors for deliveries.

## 1.40 (2025-09-23)

-   Bugfix: update or create instead
-   Enhancement: add standardized location to GMW creation

## 1.39 (2025-09-23)

-   Bugfix: geo_ohm_cables null on create signal

## 1.38 (2025-09-22)

-   Bugfix: cleanup task
-   Bugfix: correctly handle check_status on failed deliveries
-   Performance: add more concurrency to the celery instance
-   Performance: use celery retries instead of sleep

## 1.37 (2025-09-17)

-   Bugfix: status check endpoint on completed task
-   Add cleanup task for uploadtasks model
-   Bugfix: handle empty strings to None (for other sourcedoc info then GLDAddition)
-   Bugfix: handle GMW creation after succesful uploadtask
-   Bugfix: redo creation of GMW on succesful upload
-   Enhancement: add creation of GLD on succesful upload
-   Enhancement: add creation of GMN on succesful upload
-   Enhancement: add creation of FRD on succesful upload

## 1.36 (2025-09-10)

-   Hotfix: more neat filename and extension

## 1.35 (2025-09-10)

-   Change variable diameter in templates
-   Add XML version to templates

## 1.34 (2025-07-30)

-   Add NITG-Code to GMWConstruction
-   Correct TypeHelper for GLD_StartRegistration

## 1.33 (2025-07-17)

-   Hotfix: retry check v2

## 1.32 (2025-07-17)

-   Hotfix: retry count

## 1.31 (2025-07-14)

-   Enhancement: FRD templates have been improved
-   Enhancement: Added general BRO information to the docs
-   Bugfix: Added retry max to uploadtask
-   GAR: Changed Excel formatting
-   Documentation: more information to be found, more pages.

## 1.30 (2025-06-20)

-   Enhancement: Improve API Docstrings
-   Bugfix: add user-org coupling for new api pages

## 1.29 (2025-06-18)

-   Enhancement: further testing
-   Enhancement: GLD-Bulk naming
-   Enhancement: Improve error logging for better upload task information
-   Feature: added removal option
-   Feature: added gmw-duplicates handler
-   Feature: add GMW ids endpoint for quick id retrieval
-   Feature: add GMW overview endpoint for overview view retrieval
-   Feature: add GLD ids endpoint for quick id retrieval
-   Feature: add GLD overview endpoint for overview view retrieval
-   Feature: add GMN ids endpoint for quick id retrieval
-   Feature: add GMN overview endpoint for overview view retrieval
-   Feature: add FRD ids endpoint for quick id retrieval
-   Feature: add FRD overview endpoint for overview view retrieval
-   Feature: add GAR ids endpoint for quick id retrieval
-   Feature: add UploadTask overview endpoint for overview view retrieval
-   Bugfix: GMN-Import task
-   Bugfix: Uploadtask correction routing

## 1.28 (2025-05-12)

-   Enhancement: Allow ZIP files for GLD-Bulkuploads

## 1.27 (2025-05-12)

-   Bugfix: share docker volumes
-   Bugfix: use alias for bulk to uploadtask
-   Enhancement: improve serializer functionality for bulk

## 1.26 (2025-05-08)

-   Hotfix: get data owner instance

## 1.25 (2025-05-08)

-   Still import if internal ID not retrievable

## 1.24 (2025-05-08)

Quite a big rework. Both for better performance and conforming to python norms.

-   Added additional celery worker: ['default', 'upload']
-   Converted Pydantic Models to snake_case
-   Added internal id for GMW (if available in bronhouder portaal)
-   Improved logging during upload task
-   Improved serialization
-   Improved sourcedocument error response
-   Added BRO-ID on UploadTask completed log
-   Added more tests

## 1.23 (2025-04-04)

-   Hotfix: Add request timeouts

## 1.22 (2025-04-04)

-   Functionality: Add GMN-IntermediateEvents
-   Enhancement: Improve GLD-ReplaceBulk
-   Enhancement: Char to Datefield for Observations (start, end result)
-   Enhancement: Extend GMW documentation
-   Enhancement: Improve admin functionality for GMN, GLD and GMW
-   Enhancement: Improve logger settings
-   Enhancement: Add retry to BRO import
-   Maintenance: Add additional testing

## 1.21 (2025-03-21)

-   Improve prometheus setup
-   Enhancement: GLD-BulkImport datetime/text handling

## 1.20 (2025-03-19)

-   Add prometheus setup for monitoring
-   Bugfix: GMN-Eventtype import

## 1.19 (2025-03-12)

-   Enhancement: Add additional testing
-   Enhancement: Further improvements to GMN-Import
-   Enhancement: Format CHANGES.md

## 1.18 (2025-03-12)

-   Enhancement: Add request-types to bulkuploads
-   Enhancement: Allow GLD-Addition ReplaceRequests to be send through bulk
-   Enhancement: Improve GMW UploadModels
-   Rework: Update the GMN-Measuring point import

## 1.17 (2025-02-27)

-   Bugfix: GLD-import process_reference retrieval
-   Bugfix: GLD-Addition improve controlemeting handling

## 1.16 (2025-02-26)

-   Bugfix: GAR-CorrectionRequest

## 1.15 (2025-02-25)

-   Enhancement: beginPosition & endPosition gld
-   Added GAR-CorrectionRequest

## 1.14 (2025-02-18)

-   Hotfix: GLD-non-existent time

## 1.13 (2025-02-18)

-   Bugfix: GLD-Bulk
-   Import: Improve Observations import

## 1.12 (2025-02-17)

-   Bugfix: resolve errors

## 1.11 (2025-02-17)

-   Bugfix: add correctionReason to signal

## 1.10 (2025-02-17)

-   Docs: Add basic front-end information
-   Enhancement: improve bulkupload list performance
-   Bugfix: signal to correct insert

## 1.9 (2025-02-14)

-   Enhancement: GLD-Import handle summer-winter time

## 1.8 (2025-02-14)

-   Hotfix: Temporarily fix validationStatus

## 1.7 (2025-02-14)

-   Enhancement: GLD-Bulk handling of caps and uncomplete censorReason

## 1.6 (2025-02-14)

-   Hotfix: GLD-BulkUpload

## 1.5 (2025-02-14)

-   Enhancement: accept Excel in .zip folders for bulkimports
-   GLD-Addition template status

## 1.4 (2025-02-13)

-   Hotfix: GLD-Bulk time to isoformat
-   Hotfix: generate uuids for bulk

## 1.3 (2025-02-13)

-   Hotfix: GMW-Construction templates

## 1.2 (2025-02-13)

-   Enhancement: allow for YYYY-MM-DD HH:MM:SS time format in timeseriesFiles
-   Bugfix: Import of GLDs with multiple links to GMN now work again
-   Bugfix: GMW-Construction templates

## 1.1 (2025-02-11)

-   Hotfix: template formatting

## 1.0 (2025-02-11)

-   Bugfix: GLD-Closure template
-   Bugfix: GLD-Addition delete template
-   Bugfix: GLD-StartRegistration replace template
-   Bugfix: GMN-Closure registration template
-   Bugfix: GLD-Importer
-   Bugfix: GMW-PositionsMeasuring template order correction
-   Enhancement: Do not require underPrivilige for GMW
-   Enhancement: Autocorrect to insert when 'gebeurtenis mag niet voor de laatst geregistreerde gebeurtenis' in error.
-   Enhancement: Templates formatting
-   Enhancement: Uploadtasks - GLDAddition timeValuePairs -> timeValuePairsCount for improved performance
-   Added GLD-Observations to import
-   Added GMN-MeasuringPoint to bulk-import
-   Added GMN-IDs to GLD import
-   Added GMW-DeleteRequests

## 0.77 (2025-01-02)

-   Bugfix: GLD-Addition DateStamp

## 0.76 (2025-01-02)

-   Minor bugfix

## 0.75 (2024-12-20)

-   Hotfix: Correct IDs for Move GMN-StartRegistration

## 0.74 (2024-12-20)

-   Improved GLD-Bulk
-   Added testing to GLD-Bulk
-   Hotfix: Add correct namespace to GMW_Insert XMLs

## 0.73 (2024-12-19)

-   Add Events Endpoint
-   Add Events Import
-   Improve the docs
-   Enhancement: Allow GLD-Addition date and resultTime to be unknown (IMBRO/A)
-   Bugfix: GMW-Positions order
-   Bugfix: Add correction reason to GMW-InsertRequests

## 0.72 (2024-12-17)

-   Add sourcedocument data to API.BulkImport
-   Add insert GMW-documents
-   Bugfix: correct GroundLevelPosition type

## 0.71 (2024-12-17)

-   Bugfix: Reorder GMW_GroundLevel wellStability and groundLevelStable

## 0.70 (2024-12-17)

-   Bugfix: GMW_PositionsMeasuring datamodel correction

## 0.69 (2024-12-17)

-   Fix pytest

## 0.68 (2024-12-17)

-   Bugfix: correct datamodels for GMW_Lengthening and GMW_GroundLevel
-   Bugfix: correct GMW_Lengthening templates to work with new datamodel

## 0.67 (2024-12-16)

-   Update the docs
-   Add the GLD Endpoints and models
-   Add GLD option to bulk endpoint
-   Enhancement: Allow for unknown construction date (IMBRO/A)

## 0.66 (2024-12-05)

-   Hotfix: WellStability template error

## 0.65 (2024-11-27)

-   Include wellStability when groundLevelStable is unknown

## 0.64 (2024-11-20)

-   Add NITG-Code to GMW_Construction (Registration, Replace, Move)

## 0.63 (2024-11-19)

-   Hotfix: Correct GMW-Move correctionReason = gmn -> gmw

## 0.62 (2024-11-19)

-   Hotfix: Correct GLD-Censor reason & fix GARBulkupload command

## 0.61 (2024-11-19)

-   Hotfix: Correct GLD-DeleteRequests (Addition, Start)

## 0.60 (2024-11-18)

-   Hotfix: Add InterpolationType to GLD-Addition

## 0.59 (2024-11-18)

-   Hotfix: Correct minor GLD-Addition bug

## 0.58 (2024-11-18)

-   Improve templates
-   Add GMW MoveRequest templates
-   Correct GLD-Addition templates
-   Create the initial requirements for GLD CSV-Import

## 0.57 (2024-11-07)

-   Auto create underPrivilege based on quality regime for GMW
-   Fix issue with null values for groundLevelPosition and tubeTopDiameter

## 0.56 (2024-11-05)

-   Fix import task to include: Horinzontal Positioning Method, Well Construction Date and Tube Top Diameter.

## 0.55 (2024-11-04)

-   Auto fill underPrivilige
-   Correct tubeTopDiameter optionality

## 0.54 (2024-11-04)

-   Allowed tubeTopDiameter to be absent
-   Minor bugfix: Insert GMN MeasuringPoint

## 0.53 (2024-10-31)

-   Update Delete GMN_TubeReference
-   GMN MeasuringPoints bugfix

## 0.52 (2024-10-31)

-   Improved GMW datamodel
-   Bugfixes

## 0.51 (2024-10-30)

-   Documented release process

## 0.50 (2024-10-18)

-   Created all GMW-Event templates
-   Updated GMN and GLD templates
-   Minor bugfixes

## 0.50 (2024-10-18)

-   Added all GMW-Event templates
-   Improved GLD and GMN templates
-   Minor bugfixes

## 0.49 (2024-09-24)

-   Added view XML endpoint

## 0.48 (2024-09-24)

-   Hotfix: removed 500 on GAR endpoint when more GMWS exist for a BRO ID

## 0.47 (2024-09-23)

-   Gelderland GAR process

## 0.46 (2024-09-23)

-   Gelderland GAR process

## 0.45 (2024-09-20)

-   Gelderland GAR process

## 0.44 (2024-09-20)

-   Gelderland GAR process

## 0.43 (2024-09-20)

-   Gelderland GAR process

## 0.42 (2024-09-20)

-   Gelderland GAR process

## 0.41 (2024-09-20)

-   Gelderland GAR process

## 0.40 (2024-09-20)

-   Gelderland GAR process

## 0.39 (2024-09-20)

-   Gelderland GAR process

## 0.38 (2024-09-20)

-   Devilvery accountable party back, but different order

## 0.37 (2024-09-20)

-   Removed delivery accountable party from gar

## 0.36 (2024-09-19)

-   Gar upload test

## 0.35 (2024-09-19)

-   Addded underprivelage to gar

## 0.34 (2024-09-19)

-   Fixed bug: only backfill sourcedocs if registration type = gld addition, otherwise just the old method

## 0.33 (2024-09-19)

-   fixed gar test

## 0.32 (2024-09-19)

-   added deliveryAccountableParty to GAR template and bulk upload

## 0.31 (2024-09-19)

-   Small fix for gelderland Gar bulk upload

## 0.30 (2024-09-19)

-   undo last update

## 0.29 (2024-09-19)

-   return 1st nitg code for gmw

## 0.28 (2024-09-19)

-   hotfix gar bulk upload command

## 0.27 (2024-09-19)

-   Gar bulk upload: hardcoded to input parameters

## 0.26 (2024-09-19)

-   Hotfix: GLD Additions now work

## 0.25 (2024-09-18)

-   After a 200 on the check status action on upload task instance, the log and process are now correctly updated.

## 0.24 (2024-09-17)

-   Hotfix: Fixed the GMN import

## 0.23 (2024-09-17)

-   Updated GAR bulk upload command
-   Fixed GLD template bugs

## 0.22 (2024-09-13)

-   Updated GAR bulk upload command
-   Added a lot templates (GMW registrations and replaces)

## 0.21 (2024-08-14)

-   hotfix on hotfix: top diameter -> top position in gmw import

## 0.20 (2024-08-14)

-   Hotfix: GMW import failed to show most recent data. Now the event history is used to lookup the most recent top positions.

## 0.19 (2024-08-13)

-   Installed mails

## 0.18.1 (2024-08-09)

-   Release process fix

## 0.18 (2024-08-09)

-   Simplified the signup proces with an InviteUser model

## 0.17 (2024-07-19)

-   Yet another improvement on import tasks performance

## 0.16 (2024-07-18)

-   GLD import improvements contained 1 small issue. Fixed this one in this update.

## 0.15 (2024-07-18)

-   Added gmw bro_id to monitoringtube endpoint
-   Added replace gmw construction template
-   Improved performance on GLD import

## 0.14 (2024-06-14)

-   Monitoringpoint endpoint updates
-   BRO update broke the import: fixed it

## 0.13 (2024-05-27)

-   Added GLD
-   Added FRD

## 0.12 (2024-05-24)

-   Added option to post/patch bro credentials to own organisation
-   Fixed GAR import
-   Added request counter
-   Added data flush before importing. This makes sure that deleted data in the BRO doesnt stay forever in the BROSTAR API.

## 0.11 (2024-05-14)

-   Dawaco gar bulk upload

## 0.10 (2024-05-02)

-   Added gmw/gmn/upload/import tests
-   Added GAR Template + tests
-   Added BulkUpload model & Endpoint. Currently it supports the GAR bulk upload, where csv/excel files can be uploaded.
-   Added Api_tokens
-   Added support for user-uploaded files

## 0.9 (2024-04-23)

-   Added bulk import tests
-   Added pydantic to dependencies
-   Added validation on the metadata and srcdocdata input of the uploadtask endpoint
-   Added an organisation list endpoint, which can be used as organisation_name:kvk_number mapping

## 0.8 (2024-04-18)

-   Made internal brostar_api version number available

## 0.7 (2024-04-18)

-   Changed the bronhouder-api url by adding www. Didn't work without.

## 0.6 (2024-04-17)

-   Hotfix: fixed 4 non working endpoints. Changed mixin/serializer setup.

## 0.5 (2024-04-17)

-   Hotfix: fixed the import bug for GMN's with a single measuringpoint
-   Added mypy to the project

## 0.4 (2024-04-10)

-   Hotfix: importtasks endpoint was accidentaly renamed to ImportTaskViewSet. Back to importtasks.
-   Added tests for api views and serializers

## 0.3 (2024-04-09)

-   Hotfix: savemethods of upload and import tasks were buggy

## 0.2 (2024-04-09)

-   Made BRO portal (demo/production) configurable. The default is to use the demo portal, of course. Set `USE_BRO_PRODUCTION` environment variable to `true` for production.

## 0.1 (2024-04-09)

-   Initial set of functionality, including API
-   Added login functionality
-   Building docker images for use in the N&S deployment
-   Added basic tests and formatting checks
