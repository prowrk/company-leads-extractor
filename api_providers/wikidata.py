import requests

API = "https://www.wikidata.org/w/api.php"
HEADERS = {"User-Agent": "CompanyLeadsExtractor/1.0 (company data enrichment)"}


def _label(entity_id):
    if not entity_id:
        return ""
    try:
        response = requests.get(
            API,
            params={
                "action": "wbgetentities",
                "ids": entity_id,
                "props": "labels",
                "languages": "en",
                "format": "json",
            },
            headers=HEADERS,
            timeout=20,
        )
        response.raise_for_status()
        entity = response.json().get("entities", {}).get(entity_id, {})
        return entity.get("labels", {}).get("en", {}).get("value", "")
    except requests.RequestException:
        return ""


def lookup_company(company_name):
    """Return company-level facts only; require an exact name match."""
    response = requests.get(
        API,
        params={
            "action": "wbsearchentities",
            "search": company_name,
            "language": "en",
            "uselang": "en",
            "type": "item",
            "limit": 5,
            "format": "json",
        },
        headers=HEADERS,
        timeout=20,
    )
    response.raise_for_status()

    def normalize(value):
        return " ".join((value or "").casefold().split())

    match = next(
        (
            item for item in response.json().get("search", [])
            if normalize(item.get("label")) == normalize(company_name)
        ),
        None,
    )
    if not match:
        return {}

    entity_id = match["id"]
    details_response = requests.get(
        API,
        params={
            "action": "wbgetentities",
            "ids": entity_id,
            "props": "labels|descriptions|claims",
            "languages": "en",
            "format": "json",
        },
        headers=HEADERS,
        timeout=20,
    )
    details_response.raise_for_status()
    entity = details_response.json().get("entities", {}).get(entity_id, {})
    claims = entity.get("claims", {})

    def first_entity_id(property_id):
        try:
            return claims[property_id][0]["mainsnak"]["datavalue"]["value"]["id"]
        except (KeyError, IndexError, TypeError):
            return ""

    website = ""
    try:
        website = claims["P856"][0]["mainsnak"]["datavalue"]["value"]
    except (KeyError, IndexError, TypeError):
        pass

    country_id = first_entity_id("P17")
    industry_id = first_entity_id("P452")

    return {
        "company_name": entity.get("labels", {}).get("en", {}).get("value", ""),
        "description": entity.get("descriptions", {}).get("en", {}).get("value", ""),
        "website": website,
        "country": _label(country_id),
        "industry": _label(industry_id),
        "source_url": f"https://www.wikidata.org/wiki/{entity_id}",
    }
