# BROSTAR API

BROSTAR makes it easier to manage and deliver data to the Dutch *Basisregistratie Ondergrond* (BRO). The backend in this repository provides an API for importing, storing, and delivering BRO data. It is open source and can be self-hosted.

The BROSTAR web application is built and hosted by Nelen & Schuurmans. It provides forms for managing BRO data without requiring programming experience. See [brostar.nl](https://www.brostar.nl) for product information or contact [info@nelen-schuurmans.nl](mailto:info@nelen-schuurmans.nl).

## What the API does

- **Import tasks** import BRO objects for a domain, organisation (KvK), and project.
- **Upload tasks** accept JSON, create and validate the corresponding XML, deliver it to the BRO, and expose the task status.
- Other endpoints expose the assets imported from the BRO.

## Bronhouderportaal API v3

BROSTAR integrates with Bronhouderportaal API v3. Deliveries and imports use the v3 OAuth 2.0 flow and bearer access tokens; v2 tokens are not a substitute for the v3 credentials. The access token is obtained and refreshed by BROSTAR as needed. Configure the organisation with its v3 credentials before starting imports or uploads.

The public and demo environments are selected with `USE_BRO_PRODUCTION`: production uses `https://www.bronhouderportaal-bro.nl`, while the default non-production configuration uses `https://demo.bronhouderportaal-bro.nl`.

## Asynchronous task processing

API requests create task records and dispatch work to Celery through Redis. The API response does not wait for the full import or delivery; check the task record for its status, progress, and log.

- The **default worker** handles import orchestration and most individual object imports.
- The **GLD import queue** handles individual GLD imports separately and at a lower rate, to limit requests to the BRO.
- The **upload worker** processes uploads: it generates XML, validates it, delivers it, and checks delivery status. It also handles upload-related work such as bulk uploads.
- **Celery Beat** periodically schedules recovery of stalled tasks so they can be picked up and processed again by workers.

The Docker Compose development setup starts separate workers for the default/GLD import queues and the upload queue. The production deployment also runs the Beat scheduler.

## Backend development

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) first. `uv` uses `pyproject.toml` and the checked-in `uv.lock` to install a reproducible environment.

### Run the application with Docker Compose

Docker Compose starts PostgreSQL, Redis, the API, and the Celery workers:

```shell
docker compose build
docker compose up
```

The API is available at `http://localhost:8000`. Run Django management commands or tests in the web container:

```shell
docker compose run --rm web uv run python manage.py migrate
docker compose run --rm web uv run python manage.py createsuperuser
docker compose run --rm web uv run pytest
```

### Work with the Python environment locally

Sync the project dependencies and development dependency group:

```shell
uv sync
uv run python manage.py migrate
uv run pytest
uv run pre-commit install
uv run pre-commit run --all-files
```

The local application needs PostgreSQL and Redis. Configure the required environment variables for your setup before running Django commands. In development, create an organisation, set its KvK number and BRO v3 credentials, and link a user profile to that organisation.

When dependencies change, update `pyproject.toml` and regenerate the lock file with `uv lock`. Run `uv sync` to install the updated, locked dependencies.

## Internal deployment and releases

This is a public project. Deployment configuration and secrets are kept in the private [brostar-site repository](https://github.com/nens/brostar-site). BROSTAR is deployed with Docker Compose to [staging.brostar.nl](https://staging.brostar.nl) and [brostar.nl](https://www.brostar.nl); see that repository for internal deployment instructions.

Releases are made with `zest.releaser`. Run `fullrelease` from an environment where it is installed to update the release date and version and create a Git tag.

## Build the documentation

BROSTAR documentation uses MkDocs. To serve it locally:

```shell
cd docs
uv run --with-requirements requirements.txt mkdocs serve
```

The documentation is available at `http://127.0.0.1:8000/`. GitHub automatically builds the documentation from the `main` branch and publishes it at [docs.brostar.nl](https://docs.brostar.nl/).
