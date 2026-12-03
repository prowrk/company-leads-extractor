import os
import ipaddress
import json
import re
import logging
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import requests
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
KEYWORDS_FILE = BASE_DIR / "generated_keywords.txt"
OUTPUT_FILE = BASE_DIR / "data" / "discovered_urls.txt"
LOG_FILE = BASE_DIR / "logs" / "discovery.log"

load_dotenv(BASE_DIR / ".env")

SERPER_API_KEY = os.getenv("SERPER_API_KEY", "").strip()
DISCOVERY_MODE = os.getenv("DISCOVERY_MODE", "mock").strip().lower()
LIVE_API_APPROVED = os.getenv("LIVE_API_APPROVED", "false").strip().lower() == "true"

SERPER_ENDPOINT = "https://google.serper.dev/search"
BRAVE_API_KEY = os.getenv("BRAVE_API_KEY", "").strip()
BRAVE_ENDPOINT = "https://api.search.brave.com/res/v1/web/search"

# Conservative live-search limit to protect free-tier API quota.
MAX_LIVE_SEARCH_QUERIES = 5

BLOCKED_DOMAINS = {
    "facebook.com",
    "instagram.com",
    "linkedin.com",
    "youtube.com",
    "tiktok.com",
    "x.com",
    "twitter.com",
    "reddit.com",
    "wikipedia.org",
    "medium.com",
    "wordpress.com",
    "blogspot.com",
    "gov",
    "gov.au",
    "govt.nz",
}

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def load_keywords():
    if not KEYWORDS_FILE.exists():
        raise FileNotFoundError(
            f"Keyword file not found: {KEYWORDS_FILE}"
        )

    return [
        line.strip()
        for line in KEYWORDS_FILE.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]


def normalize_url(url):
    try:
        parsed = urlparse(url.strip())

        if parsed.scheme not in ("http", "https"):
            return None

        if not parsed.hostname:
            return None

        host = parsed.hostname.lower()

        if host.startswith("www."):
            host = host[4:]

        # Ignore IP addresses and malformed hostnames.
        try:
            ipaddress.ip_address(host)
            return None
        except ValueError:
            pass

        if "." not in host or " " in host:
            return None

        path = parsed.path.rstrip("/")

        return urlunparse((
            "https",
            host,
            path,
            "",
            "",
            "",
        ))

    except (ValueError, AttributeError):
        return None


def is_blocked_domain(url):
    hostname = urlparse(url).hostname or ""
    hostname = hostname.lower()

    for blocked in BLOCKED_DOMAINS:
        if blocked.startswith("."):
            if hostname.endswith(blocked):
                return True
        elif hostname == blocked or hostname.endswith("." + blocked):
            return True

    # Government domains are excluded.
    if hostname.endswith(".gov") or hostname.endswith(".gov.au"):
        return True

    if hostname.endswith(".govt.nz"):
        return True

    return False



def search_mock(query):
    """Return local sample results without making network requests."""
    mock_file = BASE_DIR / "data" / "test" / "mock_search_results.json"

    if not mock_file.exists():
        logging.warning("Mock results file not found: %s", mock_file)
        return []

    try:
        with mock_file.open("r", encoding="utf-8") as file:
            mock_results = json.load(file)

        return mock_results.get(query, [])

    except (OSError, json.JSONDecodeError) as error:
        logging.error("Could not load mock results: %s", error)
        return []

def search_serper(query):
    # Safety lock: live requests require explicit live mode.
    if DISCOVERY_MODE != "live" or not LIVE_API_APPROVED:
        logging.warning(
            "Live search blocked. Mode=%s, approval=%s",
            DISCOVERY_MODE,
            LIVE_API_APPROVED,
        )
        return []

    if not SERPER_API_KEY:
        return []

    headers = {
        "X-API-KEY": SERPER_API_KEY,
        "Content-Type": "application/json",
    }

    payload = {
        "q": query,
        "num": 10,
    }

    try:
        response = requests.post(
            SERPER_ENDPOINT,
            headers=headers,
            json=payload,
            timeout=30,
        )

        response.raise_for_status()
        data = response.json()

        return [
            item.get("link", "")
            for item in data.get("organic", [])
            if item.get("link")
        ]

    except requests.RequestException as error:
        logging.error("Search failed for %r: %s", query, error)
        return []



def search_brave(query):
    """Search Brave for company websites when live use is approved."""
    if DISCOVERY_MODE != "live" or not LIVE_API_APPROVED:
        logging.warning("Brave search blocked: live approval is disabled.")
        return []

    if not BRAVE_API_KEY:
        logging.warning("Brave API key is not configured.")
        return []

    headers = {
        "Accept": "application/json",
        "X-Subscription-Token": BRAVE_API_KEY,
    }

    try:
        response = requests.get(
            BRAVE_ENDPOINT,
            headers=headers,
            params={"q": query, "count": 10},
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()

        return [
            item.get("url", "")
            for item in data.get("web", {}).get("results", [])
            if item.get("url")
        ]

    except (requests.RequestException, ValueError) as error:
        logging.error("Brave search failed for %r: %s", query, error)
        return []


def discover_urls(keywords=None):
    """Discover unique URLs for this scan only.

    Mock mode uses local fixtures and never makes network requests.
    Live mode requires explicit DISCOVERY_MODE=live.
    """
    keywords = keywords if keywords is not None else load_keywords()

    if DISCOVERY_MODE not in ("mock", "live"):
        print(f"Invalid discovery mode: {DISCOVERY_MODE}")
        print("Use mock or live.")
        return []

    if DISCOVERY_MODE == "mock":
        print("Discovery mode: mock")
        print("Using local sample results. No API requests will be made.")

    if DISCOVERY_MODE == "live" and not LIVE_API_APPROVED:
        print("Live discovery is blocked: manual API approval is false.")
        print("Set LIVE_API_APPROVED=true only when you explicitly approve live use.")
        return []

    if DISCOVERY_MODE == "live" and not (SERPER_API_KEY or BRAVE_API_KEY):
        print("No Serper or Brave API key configured.")
        print("No live search has been performed.")
        return []

    if DISCOVERY_MODE == "live":
        original_count = len(keywords)
        keywords = keywords[:MAX_LIVE_SEARCH_QUERIES]
        if original_count > len(keywords):
            print(
                f"Live search limit: using {len(keywords)} of "
                f"{original_count} keywords this scan."
            )

    found = set()
    total = len(keywords)

    for number, keyword in enumerate(keywords, start=1):
        print(f"[{number}/{total}] Searching: {keyword}")

        if DISCOVERY_MODE == "mock":
            urls = search_mock(keyword)
        elif SERPER_API_KEY:
            urls = search_serper(keyword)
        else:
            urls = search_brave(keyword)

        for url in urls:
            normalized = normalize_url(url)

            if normalized and not is_blocked_domain(normalized):
                found.add(normalized)

    results = sorted(found)

    # Preserve previously discovered URLs across scans.
    existing = set()

    if OUTPUT_FILE.exists():
        for line in OUTPUT_FILE.read_text(encoding="utf-8").splitlines():
            normalized = normalize_url(line.strip())

            if normalized and not is_blocked_domain(normalized):
                existing.add(normalized)

    all_urls = sorted(existing | found)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(
        "\n".join(all_urls) + ("\n" if all_urls else ""),
        encoding="utf-8",
    )

    logging.info(
        "Discovery finished. Current scan: %s URLs. Total saved: %s URLs.",
        len(results),
        len(all_urls),
    )

    print(f"\nUnique URLs found for this scan: {len(results)}")
    print(f"Total unique URLs saved across scans: {len(all_urls)}")
    print(f"Saved to: {OUTPUT_FILE}")

    return results


if __name__ == "__main__":
    discover_urls()
