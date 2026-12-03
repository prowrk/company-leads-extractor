import ssl
import http.client
import ipaddress
import socket
from urllib.parse import urljoin, urlparse, urlunparse, quote
import re
import json
import logging
from pathlib import Path

from bs4 import BeautifulSoup

logging.basicConfig(
    filename="logs/crawler.log",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

PAGE_KEYWORDS = {
    "about": ["about", "company", "who-we-are", "our-story"],
    "contact": ["contact", "get-in-touch"],
    "team": [
        "team", "leadership", "management", "directors",
        "staff", "executives", "executive-team",
        "our-people", "our-leadership", "board-of-directors",
        "meet-the-team", "people",
    ],
    "procurement": [
        "procurement", "purchasing", "sourcing",
        "vendor-management", "supplier-management",
    ],
    "operations": [
        "operations", "manufacturing", "production",
        "supply-chain", "logistics",
    ],
    "departments": [
        "departments", "engineering", "quality",
        "sales", "finance", "human-resources",
    ],
}

JOB_TITLES = [
    # Executive leadership
    "chief executive officer", "ceo",
    "chief operating officer", "coo",
    "chief financial officer", "cfo",
    "chief technology officer", "cto",
    "chief information officer", "cio",
    "chief marketing officer", "cmo",
    "chief human resources officer",
    "chief procurement officer",
    "chief commercial officer",
    "president", "vice president",
    "vp of procurement", "vp of operations",
    "vp of supply chain", "vp of engineering",
    "founder", "co-founder", "business owner",
    "company owner", "managing director",
    "managing partner", "executive director",

    # Procurement and vendor management
    "procurement director", "director of procurement",
    "procurement manager", "head of procurement",
    "procurement officer", "procurement specialist",
    "purchasing director", "purchasing manager",
    "purchasing officer", "purchasing supervisor",
    "strategic sourcing director", "strategic sourcing manager",
    "sourcing manager", "sourcing director",
    "vendor management director", "vendor manager",
    "supplier relationship manager",

    # Supply chain and logistics
    "supply chain director", "director of supply chain",
    "supply chain manager", "head of supply chain",
    "logistics director", "director of logistics",
    "logistics manager", "distribution manager",
    "warehouse director", "warehouse manager",
    "head of distribution", "fleet manager",

    # Operations and production
    "chief operating officer",
    "operations director", "director of operations",
    "head of operations", "operations manager",
    "plant manager", "production director",
    "production manager", "factory manager",
    "manufacturing director", "manufacturing manager",

    # Engineering and maintenance
    "chief engineer", "engineering director",
    "director of engineering", "head of engineering",
    "engineering manager", "maintenance director",
    "maintenance manager", "facilities manager",
    "technical director", "technical manager",

    # Quality and compliance
    "quality director", "director of quality",
    "quality assurance manager", "quality control manager",
    "quality manager", "head of quality",
    "compliance director", "compliance manager",
    "health and safety manager", "hse manager",

    # Sales and business development
    "sales director", "director of sales",
    "head of sales", "sales manager",
    "business development director",
    "business development manager",
    "commercial director", "account director",

    # Marketing and customer service
    "marketing director", "director of marketing",
    "head of marketing", "marketing manager",
    "customer service director", "customer service manager",
    "customer experience manager",

    # Human resources
    "hr director", "human resources director",
    "head of human resources", "hr manager",
    "human resources manager", "talent acquisition manager",

    # Finance
    "finance director", "director of finance",
    "head of finance", "finance manager", "controller",

    # Information technology
    "it director", "director of it", "head of it",
    "it manager", "information technology manager",
    "information security director",

    # Legal and administration
    "general counsel", "legal director",
    "legal manager", "administration director",
    "administrative manager",

    # General management
    "general manager", "company president",
    "regional director", "regional manager",
    "director", "manager",
]

FIXTURE_ROOT = (
    Path(__file__).resolve().parent
    / "data"
    / "test"
    / "websites"
)


def is_approved_fixture_path(path):
    try:
        approved_root = FIXTURE_ROOT.resolve(strict=True)
        resolved_path = Path(path).resolve(strict=True)
        resolved_path.relative_to(approved_root)

        return (
            resolved_path.is_file()
            and resolved_path.suffix.lower() == ".html"
        )
    except (OSError, ValueError, RuntimeError):
        return False


def read_local_page(path):
    path = Path(path)

    if not is_approved_fixture_path(path):
        logging.warning("Blocked unapproved local page: %s", path)
        return None

    try:
        return BeautifulSoup(
            path.read_text(encoding="utf-8"),
            "lxml",
        )
    except (OSError, UnicodeDecodeError) as error:
        logging.error("Could not read %s: %s", path, error)
        return None


def extract_emails(text):
    pattern = r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"
    return sorted(set(re.findall(pattern, text, re.IGNORECASE)))


def extract_phone_numbers(text):
    """Extract plausible phone numbers without treating decimal data as phones."""
    pattern = r"(?<![\w.])\+?\d(?:[\d\s()-]{5,}\d)(?!\w)"
    phones = set()

    for match in re.findall(pattern, text):
        normalized = re.sub(r"\s+", " ", match).strip()
        digit_count = sum(character.isdigit() for character in normalized)

        if 7 <= digit_count <= 15:
            phones.add(normalized)

    return sorted(phones)



def extract_tel_links(soup):
    """Extract plausible phone numbers from clickable tel: links."""
    phones = set()

    for link in soup.find_all("a", href=True):
        href = link["href"].strip()

        if href.lower().startswith("tel:"):
            telephone = href[4:].split("?", 1)[0].strip()
            phones.update(extract_phone_numbers(telephone))

    return sorted(phones)


def extract_company_address(soup):
    # 1. Check Schema.org structured address data.
    for tag in soup.find_all(attrs={"itemprop": "streetAddress"}):
        street = tag.get_text(" ", strip=True)

        if street:
            parts = [street]

            for field in ("addressLocality", "addressRegion", "postalCode", "addressCountry"):
                value = soup.find(attrs={"itemprop": field})
                if value:
                    text = value.get("content") or value.get_text(" ", strip=True)
                    if text and text not in parts:
                        parts.append(text)

            return ", ".join(parts)

    # 2. Check semantic HTML address elements.
    address_tag = soup.find("address")
    if address_tag:
        address = address_tag.get_text(" ", strip=True)
        if address:
            return address

    # 3. Check clearly labelled address text.
    for tag in soup.find_all(["p", "div", "span", "li"]):
        text = tag.get_text(" ", strip=True)

        if re.match(
            r"^(head office|headquarters|office address|business address|address)\s*:",
            text,
            re.IGNORECASE,
        ):
            address = re.sub(
                r"^(head office|headquarters|office address|business address|address)\s*:\s*",
                "",
                text,
                flags=re.IGNORECASE,
            ).strip()

            if address:
                return address

    return ""

def extract_company_details(soup):
    title = soup.title.get_text(" ", strip=True) if soup.title else ""

    heading = soup.find("h1")
    name = heading.get_text(" ", strip=True) if heading else title

    description_tag = soup.find(
        "meta",
        attrs={"name": "description"},
    )

    description = (
        description_tag.get("content", "").strip()
        if description_tag else ""
    )

    text = soup.get_text(" ", strip=True)

    return {
        "company_name": name,
        "description": description,
        "address": extract_company_address(soup),
        "emails": extract_emails(text),
        "phones": extract_phone_numbers(text),
    }


def discover_local_pages(soup, base_directory):
    pages = {
        "home": str(Path(base_directory) / "index.html")
    }

    for link in soup.find_all("a", href=True):
        href = link["href"].strip()

        if href.startswith(("http://", "https://", "//")):
            continue

        filename = Path(href.split("?")[0]).name
        if not filename.endswith(".html"):
            continue

        label = (
            link.get_text(" ", strip=True) + " " + filename
        ).casefold()

        for page_type, keywords in PAGE_KEYWORDS.items():
            if any(word in label for word in keywords):
                pages.setdefault(
                    page_type,
                    str(Path(base_directory) / filename),
                )

    return pages


def classify_department(job_title):
    """Map a published job title to a broad business department."""
    title = str(job_title or "").casefold()

    if any(word in title for word in (
        "procurement", "purchasing", "sourcing",
        "vendor management", "vendor manager",
        "supplier relationship",
    )):
        return "Procurement"

    if any(word in title for word in (
        "supply chain", "logistics", "distribution",
        "warehouse", "fleet",
    )):
        return "Supply Chain & Logistics"

    if any(word in title for word in (
        "operations", "plant", "production",
        "factory", "manufacturing",
    )):
        return "Operations"

    if any(word in title for word in (
        "engineering", "engineer", "maintenance",
        "facilities", "technical director",
        "technical manager",
    )):
        return "Engineering & Maintenance"

    if any(word in title for word in (
        "quality", "compliance", "health and safety",
        "hse manager",
    )):
        return "Quality & Compliance"

    if any(word in title for word in (
        "sales", "business development",
        "commercial", "account director",
    )):
        return "Sales & Business Development"

    if any(word in title for word in (
        "marketing", "cmo",
    )):
        return "Marketing"

    if any(word in title for word in (
        "customer service", "customer experience",
    )):
        return "Customer Service"

    if any(word in title for word in (
        "human resources", "hr ", "hr manager",
        "talent acquisition",
    )):
        return "Human Resources"

    if any(word in title for word in (
        "finance", "financial", "controller", "cfo",
    )):
        return "Finance"

    if any(word in title for word in (
        "information technology", "it director",
        "it manager", "chief technology",
        "chief information", "information security",
    )) or any(
        acronym in {"cto", "cio"}
        for acronym in title.split()
    ):
        return "Information Technology"

    if any(word in title for word in (
        "legal", "general counsel",
    )):
        return "Legal"

    if any(word in title for word in (
        "administration", "administrative",
    )):
        return "Administration"

    if any(word in title for word in (
        "chief", "ceo", "president", "founder",
        "owner", "managing director", "managing partner",
        "vice president", "executive director",
    )):
        return "Executive Leadership"

    return "Management"


def extract_people(soup, source_url=""):
    people = []
    seen_names = set()

    selectors = [
        ".person",
        ".team-member",
        ".staff-member",
        ".profile",
        ".team-profile",
        ".leadership",
        ".employee",
        "[itemtype*='Person']",
        "article",
        "section",
    ]

    candidates = []

    for selector in selectors:
        for block in soup.select(selector):
            headings = block.find_all(["h2", "h3", "h4"])

            # Avoid treating large sections containing multiple people
            # as a single person's profile.
            if len(headings) != 1:
                continue

            candidates.append(block)

    for block in candidates:
        name_tag = block.find(["h2", "h3", "h4"])

        if not name_tag:
            continue

        name = name_tag.get_text(" ", strip=True)
        details = block.get_text(" ", strip=True)
        details_lower = details.casefold()

        if not name or name.casefold() in seen_names:
            continue

        title = next(
            (
                job_title
                for job_title in sorted(
                    JOB_TITLES,
                    key=len,
                    reverse=True,
                )
                if job_title in details_lower
            ),
            "",
        )

        # Only accept blocks that contain a recognised job title.
        if not title:
            continue

        emails = extract_emails(details)

        people.append({
            "full_name": name,
            "job_title": title,
            "department": classify_department(title),
            "emails": emails,
            "phones": extract_phone_numbers(details),
            "source_url": str(source_url),
        })

        seen_names.add(name.casefold())

    # Also extract people from Schema.org JSON-LD structured data.
    for script in soup.find_all(
        "script",
        attrs={"type": "application/ld+json"},
    ):
        try:
            structured_data = json.loads(
                script.string or script.get_text()
            )
        except (json.JSONDecodeError, TypeError):
            logging.warning("Ignoring malformed JSON-LD data.")
            continue

        def collect_person_records(item):
            if isinstance(item, list):
                for entry in item:
                    collect_person_records(entry)
                return

            if not isinstance(item, dict):
                return

            item_type = item.get("@type", [])
            if isinstance(item_type, str):
                item_type = [item_type]

            is_person = any(
                str(value).rstrip("/").split("/")[-1] == "Person"
                for value in item_type
            )

            if is_person:
                name = str(item.get("name", "")).strip()
                title = str(item.get("jobTitle", "")).strip()
                email = str(item.get("email", "")).strip()
                telephone = item.get("telephone", "")

                if isinstance(telephone, list):
                    telephone = " ".join(str(value) for value in telephone)

                if email.lower().startswith("mailto:"):
                    email = email[7:]

                if name and title and name.casefold() not in seen_names:
                    people.append({
                        "full_name": name,
                        "job_title": title,
                        "department": classify_department(title),
                        "emails": extract_emails(email),
                        "phones": extract_phone_numbers(str(telephone)),
                        "source_url": str(source_url),
                    })
                    seen_names.add(name.casefold())

            for value in item.values():
                if isinstance(value, (dict, list)):
                    collect_person_records(value)

        collect_person_records(structured_data)

    return people


def crawl_local_company(directory):
    directory = Path(directory)

    try:
        approved_root = FIXTURE_ROOT.resolve(strict=True)
        resolved_directory = directory.resolve(strict=True)
        resolved_directory.relative_to(approved_root)
    except (OSError, ValueError, RuntimeError):
        raise PermissionError(
            f"Blocked directory outside approved fixtures: {directory}"
        )

    if not resolved_directory.is_dir():
        raise NotADirectoryError(
            f"Fixture directory is not a directory: {directory}"
        )

    directory = resolved_directory
    home_path = directory / "index.html"

    home = read_local_page(home_path)

    if home is None:
        raise FileNotFoundError(f"Home page not found: {home_path}")

    company = extract_company_details(home)
    pages = discover_local_pages(home, directory)

    company["pages"] = pages
    company["people"] = []

    for page_type, page_path in pages.items():
        soup = read_local_page(page_path)

        if soup is None:
            continue

        text = soup.get_text(" ", strip=True)

        if page_type == "about":
            about_text = " ".join(
                paragraph.get_text(" ", strip=True)
                for paragraph in soup.find_all("p")
                if paragraph.get_text(" ", strip=True)
            )

            descriptions = [
                item for item in (
                    company["description"],
                    about_text,
                )
                if item
            ]

            company["description"] = " ".join(
                dict.fromkeys(descriptions)
            )

        company["emails"] = sorted(
            set(company["emails"] + extract_emails(text))
        )
        company["phones"] = sorted(
            set(company["phones"] + extract_phone_numbers(text))
        )

        if page_type == "team":
            company["people"].extend(extract_people(soup, page_path))

    logging.info(
        "Local crawl completed for %s",
        company["company_name"],
    )

    return company


if __name__ == "__main__":
    test_directory = (
        Path(__file__).resolve().parent
        / "data"
        / "test"
        / "websites"
        / "sample-manufacturer"
    )

    result = crawl_local_company(test_directory)

    print("\n=== COMPANY DETAILS ===")
    print("Company:", result["company_name"])
    print("Description:", result["description"])
    print("Emails:", result["emails"])
    print("Phones:", result["phones"])

    print("\n=== DISCOVERED PAGES ===")
    for page_type, page_path in result["pages"].items():
        print(f"{page_type}: {Path(page_path).name}")

    print("\n=== LEADERSHIP CONTACTS ===")
    for person in result["people"]:
        print(person)



def _resolve_public_target(url):
    """Validate a URL and resolve its hostname exactly once."""
    raw_url = str(url)
    if any(ord(char) < 32 or ord(char) == 127 for char in raw_url):
        raise ValueError("URL contains invalid control characters.")

    parsed = urlparse(raw_url.strip())

    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only HTTP and HTTPS URLs are allowed.")

    if not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Invalid or credential-containing URL.")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    if port not in (80, 443):
        raise ValueError("Non-standard ports are not allowed.")

    host = parsed.hostname.rstrip(".").lower()

    if host == "localhost" or host.endswith(".localhost"):
        raise ValueError("Localhost URLs are not allowed.")

    try:
        results = socket.getaddrinfo(
            host, port, type=socket.SOCK_STREAM
        )
        addresses = {
            ipaddress.ip_address(result[4][0])
            for result in results
        }
    except (OSError, ValueError):
        raise ValueError("Host could not be safely resolved.")

    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Private or non-public IP addresses are not allowed.")

    safe_url = urlunparse((
        parsed.scheme,
        parsed.netloc,
        parsed.path or "/",
        "",
        parsed.query,
        "",
    ))

    return safe_url, parsed, host, port, addresses


def validate_live_url(url):
    """Return a URL only after public-IP validation."""
    safe_url, _, _, _, _ = _resolve_public_target(url)
    return safe_url


def fetch_live_page(url, expected_domain, max_bytes=1_000_000):
    """Fetch bounded HTML directly from a previously validated public IP."""
    safe_url, parsed, host, port, addresses = _resolve_public_target(url)

    expected = expected_domain.lower().removeprefix("www.")
    if host.removeprefix("www.") != expected:
        raise ValueError("Cross-domain requests are not allowed.")

    last_error = None

    for address in addresses:
        connection = None

        try:
            connection = socket.create_connection(
                (str(address), port), timeout=15
            )
            connection.settimeout(15)

            if parsed.scheme == "https":
                context = ssl.create_default_context()
                connection = context.wrap_socket(
                    connection, server_hostname=host
                )

            request_path = quote(
                parsed.path or "/",
                safe="/%:@!$&'()*+,;=-._~",
            )
            if parsed.query:
                request_path += "?" + quote(
                    parsed.query,
                    safe="/?%:@!$&'()*+,;=-._~",
                )

            host_header = f"[{host}]" if ":" in host else host
            if port not in (80, 443):
                host_header += f":{port}"

            request = (
                f"GET {request_path} HTTP/1.1\r\n"
                f"Host: {host_header}\r\n"
                "User-Agent: CompanyLeadsExtractor/1.0\r\n"
                "Accept: text/html\r\n"
                "Accept-Encoding: identity\r\n"
                "Connection: close\r\n\r\n"
            )

            connection.sendall(request.encode("ascii"))
            response = http.client.HTTPResponse(connection)
            response.begin()

            if response.status in {301, 302, 303, 307, 308}:
                raise ValueError("Redirects are not followed.")

            if response.status != 200:
                raise ValueError(f"Website returned HTTP {response.status}.")

            content_type = response.getheader("Content-Type", "").lower()
            if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
                raise ValueError("The page is not HTML.")

            content_length = response.getheader("Content-Length")
            if content_length and int(content_length) > max_bytes:
                raise ValueError("Page exceeds the download size limit.")

            body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise ValueError("Page exceeds the download size limit.")

            charset = response.headers.get_content_charset() or "utf-8"
            return body.decode(charset, errors="replace")

        except ValueError:
            raise
        except (OSError, ssl.SSLError, http.client.HTTPException) as error:
            last_error = error
        finally:
            if connection:
                connection.close()

    raise ValueError("Could not safely fetch website.") from last_error


def discover_live_pages(soup, base_url, expected_domain):
    """Find multiple relevant same-domain company pages."""
    pages = {"home": [base_url]}
    base_host = expected_domain.lower().removeprefix("www.")

    for link in soup.find_all("a", href=True):
        href = link["href"].strip()

        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue

        absolute_url = urljoin(base_url, href)
        parsed = urlparse(absolute_url)

        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            continue

        link_host = parsed.hostname.lower().removeprefix("www.")
        if link_host != base_host:
            continue

        if parsed.path.lower().endswith((
            ".pdf", ".jpg", ".jpeg", ".png", ".gif",
            ".zip", ".doc", ".docx", ".xls", ".xlsx",
        )):
            continue

        page_url = urlunparse((
            parsed.scheme,
            parsed.netloc,
            parsed.path or "/",
            "",
            parsed.query,
            "",
        ))

        label = (
            link.get_text(" ", strip=True)
            + " "
            + parsed.path
        ).casefold()

        for page_type, keywords in PAGE_KEYWORDS.items():
            if any(word in label for word in keywords):
                pages.setdefault(page_type, [])
                if page_url not in pages[page_type]:
                    pages[page_type].append(page_url)

    return pages



def is_directory_or_ranking_page(soup):
    """Identify clear directory, registry, and company-ranking pages."""
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    heading = soup.find("h1")
    heading_text = heading.get_text(" ", strip=True) if heading else ""

    page_text = f"{title} {heading_text}".casefold()
    page_text = re.sub(r"\\s+", " ", page_text)

    strong_indicators = (
        "largest companies",
        "top companies",
        "top 25",
        "company directory",
        "business directory",
        "company registry",
        "companies by revenue",
        "companies by market cap",
        "market capitalization",
        "market capitalisation",
        "list of companies",
    )

    if any(indicator in page_text for indicator in strong_indicators):
        return True

    body = soup.body or soup
    body_text = re.sub(
        r"\\s+",
        " ",
        body.get_text(" ", strip=True).casefold(),
    )

    content_indicators = (
        "business directory",
        "company directory",
        "supplier directory",
        "directory of companies",
        "registered companies",
        "company profiles",
        "business listings",
    )

    if any(indicator in body_text for indicator in content_indicators):
        return True

    # Reject tables only when their headers clearly identify a company
    # listing and at least three company rows are present.
    company_headers = {
        "company",
        "company name",
        "business name",
        "organisation",
        "organisation name",
        "organization",
        "organization name",
    }

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue

        headers = {
            re.sub(r"\\s+", " ", cell.get_text(" ", strip=True).casefold())
            for cell in rows[0].find_all(["th", "td"])
        }

        if not headers.intersection(company_headers):
            continue

        company_rows = [
            row for row in rows[1:]
            if any(
                cell.get_text(" ", strip=True)
                for cell in row.find_all(["td", "th"])
            )
        ]

        if len(company_rows) >= 3:
            return True

    return False


def crawl_live_company(url):
    """Crawl a public company website without changing fixture crawling."""
    parsed_home = urlparse(str(url).strip())
    expected_domain = parsed_home.hostname

    if not expected_domain:
        raise ValueError("A valid company website URL is required.")

    home_html = fetch_live_page(url, expected_domain)
    home_soup = BeautifulSoup(home_html, "lxml")

    if is_directory_or_ranking_page(home_soup):
        raise ValueError(
            "Rejected directory, registry, or company-ranking page."
        )

    company = extract_company_details(home_soup)
    pages = discover_live_pages(home_soup, url, expected_domain)
    company["pages"] = pages
    company["people"] = []

    # Preserve the exact page where each general contact was found.
    company["contact_sources"] = [
        {
            "email": email,
            "phone": "",
            "source_url": url,
        }
        for email in company.get("emails", [])
    ] + [
        {
            "email": "",
            "phone": phone,
            "source_url": url,
        }
        for phone in company.get("phones", [])
    ]

    # Visit up to 20 discovered pages across all categories.
    visited_pages = 0
    max_pages = 20

    for page_type, page_urls in list(pages.items())[1:]:
        for page_url in page_urls:
            if visited_pages >= max_pages:
                logging.info("Reached the live crawl page limit.")
                break

            visited_pages += 1

            try:
                page_html = fetch_live_page(page_url, expected_domain)
                soup = BeautifulSoup(page_html, "lxml")
            except (ValueError, OSError, http.client.HTTPException) as error:
                logging.warning(
                    "Skipping live %s page %s: %s",
                    page_type,
                    page_url,
                    error,
                )
                pages[page_type].remove(page_url)
                continue

            text = soup.get_text(" ", strip=True)

            page_emails = extract_emails(text)
            page_phones = sorted(
                set(extract_phone_numbers(text) + extract_tel_links(soup))
            )

            company["contact_sources"].extend(
                [
                    {
                        "email": email,
                        "phone": "",
                        "source_url": page_url,
                    }
                    for email in page_emails
                ] + [
                    {
                        "email": "",
                        "phone": phone,
                        "source_url": page_url,
                    }
                    for phone in page_phones
                ]
            )

            company["emails"] = sorted(
                set(company["emails"] + page_emails)
            )
            company["phones"] = sorted(
                set(company["phones"] + page_phones)
            )

            if page_type == "about":
                about_text = " ".join(
                    paragraph.get_text(" ", strip=True)
                    for paragraph in soup.find_all("p")
                    if paragraph.get_text(" ", strip=True)
                )
                descriptions = [
                    item for item in (company["description"], about_text)
                    if item
                ]
                company["description"] = " ".join(
                    dict.fromkeys(descriptions)
                )

            elif page_type in {
                "team", "procurement", "operations", "departments"
            }:
                company["people"].extend(
                    extract_people(soup, page_url)
                )

        if visited_pages >= max_pages:
            break

    logging.info(
        "Live crawl completed for %s",
        company["company_name"],
    )
    return company
