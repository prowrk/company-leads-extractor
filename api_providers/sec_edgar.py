import os
import re
import requests

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
HEADERS = {}


def _normalize(value):
    value = (value or "").casefold()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def _headers():
    email = os.getenv("SEC_CONTACT_EMAIL", "").strip()
    if not email or "@" not in email:
        raise RuntimeError(
            "SEC is not configured. Set SEC_CONTACT_EMAIL privately in .env."
        )
    return {
        "User-Agent": f"CompanyLeadsExtractor/1.0 {email}",
        "Accept-Encoding": "gzip, deflate",
    }


def lookup_company(company_name):
    """Find an exact company-name match in SEC's public ticker index."""
    response = requests.get(TICKERS_URL, headers=_headers(), timeout=30)
    response.raise_for_status()

    match = None
    for item in response.json().values():
        if _normalize(item.get("title")) == _normalize(company_name):
            match = item
            break

    if not match:
        return {}

    cik = str(match["cik_str"]).zfill(10)
    submissions_url = f"https://data.sec.gov/submissions/CIK{cik}.json"
    submissions = requests.get(
        submissions_url,
        headers=_headers(),
        timeout=30,
    )
    submissions.raise_for_status()
    data = submissions.json()

    address = data.get("addresses", {}).get("business", {})
    address_parts = [
        address.get("street1", ""),
        address.get("street2", ""),
        address.get("city", ""),
        address.get("stateOrCountry", ""),
        address.get("zipCode", ""),
    ]
    address_text = ", ".join(part for part in address_parts if part)

    return {
        "company_name": data.get("name", match.get("title", "")),
        "industry": data.get("sicDescription", ""),
        "address": address_text,
        "source_url": f"https://www.sec.gov/edgar/browse/?CIK={cik}",
        "cik": cik,
    }
