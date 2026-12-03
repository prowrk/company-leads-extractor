import requests

API = "https://api.gleif.org/api/v1/lei-records"
HEADERS = {
    "User-Agent": "CompanyLeadsExtractor/1.0 (company data enrichment)",
    "Accept": "application/vnd.api+json",
}


def _normalize(value):
    return " ".join((value or "").casefold().split())


def lookup_company(company_name):
    """Find an exact legal company-name match in GLEIF public records."""
    response = requests.get(
        API,
        params={
            "filter[entity.legalName]": company_name,
            "page[size]": 10,
        },
        headers=HEADERS,
        timeout=30,
    )
    response.raise_for_status()

    records = response.json().get("data", [])

    match = next(
        (
            record for record in records
            if _normalize(
                record.get("attributes", {})
                .get("entity", {})
                .get("legalName", {})
                .get("name", "")
            ) == _normalize(company_name)
        ),
        None,
    )

    if not match:
        return {}

    attributes = match.get("attributes", {})
    entity = attributes.get("entity", {})
    legal_address = entity.get("legalAddress", {})

    address_parts = [
        legal_address.get("addressLines", [""])[0]
        if legal_address.get("addressLines")
        else "",
        legal_address.get("city", ""),
        legal_address.get("region", ""),
        legal_address.get("postalCode", ""),
    ]
    address = ", ".join(part for part in address_parts if part)

    lei = match.get("id", "")

    return {
        "company_name": entity.get("legalName", {}).get("name", ""),
        "country": legal_address.get("country", ""),
        "address": address,
        "source_url": f"https://search.gleif.org/#/record/{lei}",
    }
