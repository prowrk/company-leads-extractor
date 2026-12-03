import os
import requests
from requests.auth import HTTPBasicAuth

API = "https://api.company-information.service.gov.uk"


def lookup_company(company_name):
    """Search UK Companies House and accept exact company-name matches."""
    api_key = os.getenv("COMPANIES_HOUSE_API_KEY", "").strip()

    if not api_key:
        raise RuntimeError("Companies House API key is not configured.")

    response = requests.get(
        f"{API}/search/companies",
        params={"q": company_name, "items_per_page": 5},
        auth=HTTPBasicAuth(api_key, ""),
        headers={"Accept": "application/json"},
        timeout=30,
    )
    response.raise_for_status()

    def normalize(value):
        return " ".join((value or "").casefold().split())

    match = next(
        (
            item for item in response.json().get("items", [])
            if normalize(item.get("title")) == normalize(company_name)
        ),
        None,
    )

    if not match:
        return {}

    address = match.get("address", {})
    address_text = ", ".join(
        str(address.get(field, "")).strip()
        for field in (
            "address_line_1",
            "address_line_2",
            "locality",
            "region",
            "postal_code",
            "country",
        )
        if address.get(field)
    )

    return {
        "company_name": match.get("title", ""),
        "country": "United Kingdom",
        "address": address_text,
        "company_number": match.get("company_number", ""),
        "company_status": match.get("company_status", ""),
        "company_type": match.get("company_type", ""),
        "source_url": (
            "https://find-and-update.company-information.service.gov.uk/"
            + match.get("company_number", "")
        ),
    }
