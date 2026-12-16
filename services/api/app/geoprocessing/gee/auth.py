"""Google Earth Engine initialization helper (Colab user auth vs service account — ADR-033)."""

from __future__ import annotations

import importlib
import os
from typing import Any


def import_ee() -> Any:
    """Lazily import `earthengine-api` so non-GEE environments do not require it."""
    try:
        return importlib.import_module("ee")
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "earthengine-api is not installed in this environment. "
            "Run in Google Colab or install earthengine-api."
        ) from exc


def initialize_gee(
    *,
    project: str | None = None,
    interactive: bool = True,
    service_account: str | None = None,
    key_file: str | None = None,
) -> Any:
    """Initialize Google Earth Engine without any hardcoded credentials.

    - In Google Colab (Phase 3A / prototype): interactive `ee.Authenticate()` + `ee.Initialize`.
    - In automated workers (Phase 3B): service account key mounted via Docker secret.
    """
    ee = import_ee()
    resolved_project = project or os.environ.get("GEE_PROJECT")

    sa_email = service_account or os.environ.get("GEE_SERVICE_ACCOUNT")
    sa_key = key_file or os.environ.get("GEE_KEY_FILE")

    if sa_email and sa_key:
        credentials = ee.ServiceAccountCredentials(sa_email, sa_key)
        ee.Initialize(credentials=credentials, project=resolved_project)
        return ee

    try:
        ee.Initialize(project=resolved_project)
        return ee
    except Exception:
        if not interactive:
            raise
        ee.Authenticate()
        ee.Initialize(project=resolved_project)
        return ee
