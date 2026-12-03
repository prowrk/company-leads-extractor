import os
import logging
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv

from database import database_session

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

HUNTER_API_KEY = os.getenv("HUNTER_API_KEY", "").strip()
DISCOVERY_MODE = os.getenv("DISCOVERY_MODE", "mock").strip().lower()
LIVE_API_APPROVED = (
    os.getenv("LIVE_API_APPROVED", "false").strip().lower() == "true"
)

HUNTER_ENDPOINT = "https://api.hunter.io/v2/domain-search"


def find_domain_emails(website, company_id):
    """Find and save public business emails for an approved company domain."""
    if DISCOVERY_MODE != "live" or not LIVE_API_APPROVED:
        logging.info("Hunter skipped: live API approval is disabled.")
        return 0

    if not HUNTER_API_KEY:
        logging.warning("Hunter API key is not configured.")
        return 0

    domain = urlparse(website if "://" in website else f"https://{website}").hostname
    if not domain:
        return 0

    domain = domain.lower().removeprefix("www.")

    try:
        response = requests.get(
            HUNTER_ENDPOINT,
            params={"domain": domain, "api_key": HUNTER_API_KEY},
            timeout=30,
        )
        response.raise_for_status()
        results = response.json().get("data", {}).get("emails", [])
    except (requests.RequestException, ValueError) as error:
        logging.error("Hunter lookup failed for %s: %s", domain, error)
        return 0

    saved = 0

    with database_session() as conn:
        for item in results:
            email = item.get("value", "").strip().lower()
            if not email or "@" not in email:
                continue

            name = " ".join(
                part for part in (
                    item.get("first_name", "").strip(),
                    item.get("last_name", "").strip(),
                ) if part
            )
            title = item.get("position", "").strip()

            sources = item.get("sources", [])
            source_url = next(
                (source.get("uri", "") for source in sources if source.get("uri")),
                website,
            )

            exists = conn.execute(
                "SELECT 1 FROM people WHERE company_id = ? AND email = ?",
                (company_id, email),
            ).fetchone()

            if exists:
                continue

            conn.execute(
                """
                INSERT INTO people (
                    company_id, full_name, job_title, person_type,
                    email, email_status, source_url
                )
                VALUES (?, ?, ?, 'hunter_contact', ?, 'untested', ?)
                """,
                (company_id, name, title, email, source_url),
            )
            saved += 1

    return saved
