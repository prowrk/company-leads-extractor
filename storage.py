
import logging
from pathlib import Path
import re
from urllib.parse import urlparse

from database import database_session

logging.basicConfig(
    filename="logs/storage.log",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def get_domain(website):
    """Extract a consistent domain from a website URL."""
    if not website:
        raise ValueError("A company website is required.")

    parsed = urlparse(
        website if "://" in website else f"https://{website}"
    )

    domain = (parsed.hostname or "").lower()
    domain = re.sub(r"^www\.", "", domain)

    if not domain or "." not in domain:
        raise ValueError(f"Invalid company website: {website}")

    return domain


def save_company(company, website, country="", industry=""):
    """Save a company and its extracted contacts to SQLite."""

    domain = get_domain(website)

    company_name = company.get("company_name", "").strip()

    if not company_name:
        raise ValueError("Company name is missing.")

    def page_url(page_path):
        if not page_path:
            return ""

        page_path = str(page_path).strip()

        if page_path.startswith(("http://", "https://")):
            return page_path

        filename = Path(page_path).name

        if not filename or filename in {".", ".."}:
            return ""

        base_url = website.rstrip("/")
        return f"{base_url}/{filename}"

    pages = company.get("pages", {})

    def first_page(value):
        """Support both legacy single URLs and lists of discovered URLs."""
        if isinstance(value, (list, tuple)):
            value = value[0] if value else ""
        return page_url(value)

    contact_page = first_page(pages.get("contact", ""))
    staff_directory = first_page(pages.get("team", ""))

    with database_session() as conn:

        conn.execute(
            """
            INSERT INTO companies (
                company_name,
                domain,
                website,
                country,
                industry,
                description,
                address,
                contact_page,
                staff_directory,
                website_status,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', CURRENT_TIMESTAMP)
            ON CONFLICT(domain) DO UPDATE SET
                company_name = excluded.company_name,
                website = excluded.website,
                country = COALESCE(
                    NULLIF(excluded.country, ''),
                    companies.country
                ),
                industry = COALESCE(
                    NULLIF(excluded.industry, ''),
                    companies.industry
                ),
                description = COALESCE(
                    NULLIF(excluded.description, ''),
                    companies.description
                ),
                address = COALESCE(
                    NULLIF(excluded.address, ''),
                    companies.address
                ),
                contact_page = COALESCE(
                    NULLIF(excluded.contact_page, ''),
                    companies.contact_page
                ),
                staff_directory = COALESCE(
                    NULLIF(excluded.staff_directory, ''),
                    companies.staff_directory
                ),
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                company_name,
                domain,
                website,
                country,
                industry,
                company.get("description", ""),
                company.get("address", ""),
                contact_page,
                staff_directory,
            ),
        )

        company_id = conn.execute(
            "SELECT id FROM companies WHERE domain = ?",
            (domain,),
        ).fetchone()["id"]

        # Save publicly listed general company contact details.
        contact_sources = company.get("contact_sources")

        if isinstance(contact_sources, list):
            for contact in contact_sources:
                if not isinstance(contact, dict):
                    continue

                email = str(contact.get("email") or "").strip().lower()
                phone = str(contact.get("phone") or "").strip()
                source_url = (
                    page_url(contact.get("source_url", ""))
                    or contact_page
                )

                if email:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO people (
                            company_id,
                            person_type,
                            email,
                            email_status,
                            source_url
                        )
                        VALUES (?, 'general_contact', ?, 'untested', ?)
                        """,
                        (company_id, email, source_url),
                    )

                if phone:
                    conn.execute(
                        """
                        INSERT INTO people (
                            company_id,
                            person_type,
                            phone,
                            source_url
                        )
                        SELECT ?, 'general_contact', ?, ?
                        WHERE NOT EXISTS (
                            SELECT 1 FROM people
                            WHERE company_id = ?
                            AND phone = ?
                            AND person_type = 'general_contact'
                        )
                        """,
                        (
                            company_id,
                            phone,
                            source_url,
                            company_id,
                            phone,
                        ),
                    )
        else:
            # Backward-compatible fallback for older crawler data.
            general_emails = company.get("emails", [])
            general_phones = company.get("phones", [])

            for email in general_emails:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO people (
                        company_id,
                        person_type,
                        email,
                        email_status,
                        source_url
                    )
                    VALUES (?, 'general_contact', ?, 'untested', ?)
                    """,
                    (
                        company_id,
                        email.strip().lower(),
                        contact_page,
                    ),
                )

            for phone in general_phones:
                conn.execute(
                    """
                    INSERT INTO people (
                        company_id,
                        person_type,
                        phone,
                        source_url
                    )
                    SELECT ?, 'general_contact', ?, ?
                    WHERE NOT EXISTS (
                        SELECT 1 FROM people
                        WHERE company_id = ?
                        AND phone = ?
                        AND person_type = 'general_contact'
                    )
                    """,
                    (
                        company_id,
                        phone,
                        contact_page,
                        company_id,
                        phone,
                    ),
                )

        # Correct older general-contact records that still contain local paths.
        if contact_page:
            conn.execute(
                """
                UPDATE people
                SET source_url = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE company_id = ?
                AND person_type = 'general_contact'
                AND (
                    source_url IS NULL
                    OR source_url NOT LIKE 'http%'
                )
                """,
                (contact_page, company_id),
            )

        # Save named company decision-makers and published professional contacts.
        for person in company.get("people", []):
            name = str(person.get("full_name") or "").strip()
            job_title = str(person.get("job_title") or "").strip()
            department = str(person.get("department") or "").strip()
            source_url = page_url(person.get("source_url", ""))

            emails = person.get("emails") or []
            if isinstance(emails, str):
                emails = [emails]

            phones = person.get("phones") or []
            if isinstance(phones, str):
                phones = [phones]

            phones = [
                str(phone).strip()
                for phone in phones
                if str(phone).strip()
            ]
            phone = phones[0] if phones else None

            emails = [
                str(email).strip().lower()
                for email in emails
                if str(email).strip()
            ]

            for email in emails:
                conn.execute(
                    """
                    INSERT INTO people (
                        company_id,
                        full_name,
                        job_title,
                        department,
                        person_type,
                        email,
                        email_status,
                        phone,
                        source_url
                    )
                    VALUES (
                        ?, ?, ?, ?, 'executive', ?, 'untested', ?, ?
                    )
                    ON CONFLICT(company_id, email)
                    WHERE email IS NOT NULL AND email != ''
                    DO UPDATE SET
                        full_name = COALESCE(
                            NULLIF(excluded.full_name, ''),
                            people.full_name
                        ),
                        job_title = COALESCE(
                            NULLIF(excluded.job_title, ''),
                            people.job_title
                        ),
                        department = COALESCE(
                            NULLIF(excluded.department, ''),
                            people.department
                        ),
                        phone = COALESCE(
                            NULLIF(excluded.phone, ''),
                            people.phone
                        ),
                        source_url = COALESCE(
                            NULLIF(excluded.source_url, ''),
                            people.source_url
                        ),
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    (
                        company_id,
                        name,
                        job_title,
                        department,
                        email,
                        phone,
                        source_url,
                    ),
                )

            # Keep people even when no professional email is published.
            if name and not emails:
                conn.execute(
                    """
                    UPDATE people
                    SET
                        department = COALESCE(
                            NULLIF(?, ''),
                            department
                        ),
                        phone = COALESCE(
                            NULLIF(?, ''),
                            phone
                        ),
                        source_url = COALESCE(
                            NULLIF(?, ''),
                            source_url
                        ),
                        updated_at = CURRENT_TIMESTAMP
                    WHERE company_id = ?
                    AND full_name = ?
                    AND job_title = ?
                    AND email IS NULL
                    AND person_type = 'executive'
                    """,
                    (
                        department,
                        phone,
                        source_url,
                        company_id,
                        name,
                        job_title,
                    ),
                )

                conn.execute(
                    """
                    INSERT INTO people (
                        company_id,
                        full_name,
                        job_title,
                        department,
                        person_type,
                        phone,
                        source_url
                    )
                    SELECT ?, ?, ?, ?, 'executive', ?, ?
                    WHERE NOT EXISTS (
                        SELECT 1 FROM people
                        WHERE company_id = ?
                        AND full_name = ?
                        AND job_title = ?
                        AND email IS NULL
                        AND person_type = 'executive'
                    )
                    """,
                    (
                        company_id,
                        name,
                        job_title,
                        department,
                        phone,
                        source_url,
                        company_id,
                        name,
                        job_title,
                    ),
                )

    logging.info(
        "Saved company %s (%s)",
        company_name,
        domain,
    )

    return company_id
