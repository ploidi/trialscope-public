"""Bounded ClinicalTrials.gov API v2 retrieval."""

import json
from datetime import datetime
from time import sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

from .core import Dataset

API_ROOT = "https://clinicaltrials.gov/api/v2"
FIELDS = (
    "NCTId", "BriefTitle", "OverallStatus", "LastUpdatePostDate",
    "LeadSponsorName", "Condition", "Phase", "LocationCountry",
)


class RegistryError(Exception):
    pass


def request_json(path, parameters=None):
    url = f"{API_ROOT}/{path}"
    if parameters:
        url += "?" + urlencode(parameters)
    for delay in (1, 2, None):
        try:
            with urlopen(url, timeout=20) as response:
                payload = json.load(response)
            if not isinstance(payload, dict):
                raise RegistryError(f"Expected a JSON object from {path}")
            return payload
        except HTTPError as error:
            retryable = error.code in (408, 429, 500, 502, 503, 504)
            error.close()
            if delay is None or not retryable or (error.headers and error.headers.get("Retry-After")):
                raise RegistryError(f"Could not read ClinicalTrials.gov {path}: {error}") from error
        except ValueError as error:
            raise RegistryError(f"Could not read ClinicalTrials.gov {path}: {error}") from error
        except OSError as error:
            if delay is None:
                raise RegistryError(f"Could not read ClinicalTrials.gov {path}: {error}") from error
        sleep(delay)


def version(fetch):
    payload = fetch("version")
    api_version, timestamp = payload.get("apiVersion"), payload.get("dataTimestamp")
    if not isinstance(api_version, str) or not api_version or not isinstance(timestamp, str):
        raise RegistryError("Missing ClinicalTrials.gov version metadata")
    try:
        if "T" not in timestamp:
            raise ValueError("Expected a date and time")
        datetime.fromisoformat(timestamp)
    except ValueError as error:
        raise RegistryError("Invalid ClinicalTrials.gov dataTimestamp") from error
    return api_version, timestamp


def fetch_cohort(condition, limit, *, fetch=request_json):
    condition = condition.strip()
    if not condition or not 1 <= limit <= 10000:
        raise ValueError("Specify a condition query and a limit from 1 to 10000")
    before = version(fetch)
    records = []
    params = {
        "query.cond": condition, "pageSize": min(limit, 100),
        "fields": ",".join(FIELDS), "format": "json",
    }
    seen_tokens = set()
    while True:
        page = fetch("studies", params.copy())
        studies = page.get("studies")
        token = page.get("nextPageToken")
        if not isinstance(studies, list) or (token is not None and not isinstance(token, str)):
            raise RegistryError("Invalid ClinicalTrials.gov study page")
        records.extend(studies)
        if token and (token in seen_tokens or not studies):
            raise RegistryError("ClinicalTrials.gov pagination did not advance")
        if not token or len(records) >= limit:
            break
        seen_tokens.add(token)
        params["pageToken"] = token

    if version(fetch) != before:
        raise RegistryError("ClinicalTrials.gov refreshed during retrieval. Retry the query.")
    return Dataset(
        source="ClinicalTrials.gov", query=condition, api_version=before[0],
        source_timestamp=before[1], record_limit=limit,
        truncated=len(records) > limit or bool(token),
    ), records[:limit]
