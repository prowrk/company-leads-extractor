import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup

from crawler import validate_live_url, discover_live_pages, extract_people, crawl_live_company, extract_phone_numbers, extract_tel_links, is_directory_or_ranking_page


class LiveCrawlerTests(unittest.TestCase):

    @patch("crawler.socket.getaddrinfo")
    def test_public_url_is_accepted(self, mock_dns):
        mock_dns.return_value = [
            (2, 1, 6, "", ("93.184.216.34", 80))
        ]

        result = validate_live_url("http://example.com")

        self.assertEqual(result, "http://example.com/")

    @patch("crawler.socket.getaddrinfo")
    def test_private_ip_is_rejected(self, mock_dns):
        mock_dns.return_value = [
            (2, 1, 6, "", ("192.168.1.10", 80))
        ]

        with self.assertRaises(ValueError):
            validate_live_url("http://example.com")

    def test_non_http_scheme_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_live_url("file:///etc/passwd")

    def test_control_characters_in_url_are_rejected(self):
        invalid_urls = (
            "http://example.com/\nheader",
            "http://example.com/\rheader",
            "http://example.com/\theader",
        )

        for url in invalid_urls:
            with self.subTest(url=repr(url)):
                with self.assertRaises(ValueError):
                    validate_live_url(url)

    def test_live_page_discovery_stays_on_same_domain(self):
        html = """
        <a href="/about">About Us</a>
        <a href="/contact">Contact</a>
        <a href="/leadership">Leadership Team</a>
        <a href="https://other.example/about">External About</a>
        <a href="mailto:info@example.com">Email</a>
        <a href="/brochure.pdf">Brochure</a>
        """

        soup = BeautifulSoup(html, "html.parser")

        pages = discover_live_pages(
            soup,
            "https://example.com/",
            "example.com",
        )

        self.assertEqual(pages["about"], ["https://example.com/about"])
        self.assertEqual(pages["contact"], ["https://example.com/contact"])
        self.assertEqual(
            pages["team"],
            ["https://example.com/leadership"],
        )
        self.assertEqual(len(pages), 4)


if __name__ == "__main__":
    unittest.main()


import tempfile
from pathlib import Path

import database
from crawler import crawl_live_company
from storage import save_company


class LiveCrawlerIntegrationTests(unittest.TestCase):

    def test_live_crawl_extracts_and_saves_company(self):
        home_url = "https://example.com/"
        about_url = "https://example.com/about"
        contact_url = "https://example.com/contact"
        team_url = "https://example.com/team"

        pages = {
            home_url: """
                <html>
                <head>
                    <title>Example Manufacturing</title>
                    <meta name="description"
                          content="Industrial equipment manufacturer">
                </head>
                <body>
                    <h1>Example Manufacturing</h1>
                    <a href="/about">About</a>
                    <a href="/contact">Contact</a>
                    <a href="/team">Team</a>
                </body>
                </html>
            """,
            about_url: "<p>We manufacture industrial equipment.</p>",
            contact_url: """
                <p>Email: info@example.com</p>
                <p>Phone: +49 30 12345678</p>
            """,
            team_url: """
                <div class="team-member">
                    <h2>Alex Example</h2>
                    <p>Chief Executive Officer</p>
                    <p>alex@example.com</p>
                    <p>Phone: +49 30 98765432</p>
                </div>
            """,
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)

            with patch.object(database, "DB_FILE", temp_path / "test.db"), \
                 patch.object(database, "DATA_DIR", temp_path):
                database.initialize_database()

                with patch(
                    "crawler.fetch_live_page",
                    side_effect=lambda url, domain: pages[url],
                ) as mock_fetch:
                    company = crawl_live_company(home_url)

                self.assertEqual(mock_fetch.call_count, 4)
                self.assertEqual(
                    company["company_name"],
                    "Example Manufacturing",
                )
                self.assertIn("info@example.com", company["emails"])
                self.assertIn("+49 30 12345678", company["phones"])
                alex = next(
                    person for person in company["people"]
                    if person["full_name"] == "Alex Example"
                )
                self.assertEqual(
                    alex["department"],
                    "Executive Leadership",
                )
                self.assertIn("+49 30 98765432", alex["phones"])

                company_id = save_company(
                    company,
                    home_url,
                    "Germany",
                    "Manufacturing",
                )

                with database.get_connection() as conn:
                    saved = conn.execute(
                        "SELECT * FROM companies WHERE id = ?",
                        (company_id,),
                    ).fetchone()

                    contacts = conn.execute(
                        "SELECT * FROM people WHERE company_id = ?",
                        (company_id,),
                    ).fetchall()

                self.assertEqual(
                    saved["company_name"],
                    "Example Manufacturing",
                )
                self.assertEqual(
                    saved["contact_page"],
                    contact_url,
                )

                saved_info = next(
                    person for person in contacts
                    if person["email"] == "info@example.com"
                )
                saved_general_phone = next(
                    person for person in contacts
                    if person["phone"] == "+49 30 12345678"
                    and person["person_type"] == "general_contact"
                )
                self.assertEqual(
                    saved_info["source_url"],
                    contact_url,
                )
                self.assertEqual(
                    saved_general_phone["source_url"],
                    contact_url,
                )

                saved_alex = next(
                    person for person in contacts
                    if person["email"] == "alex@example.com"
                )
                self.assertEqual(
                    saved_alex["department"],
                    "Executive Leadership",
                )
                self.assertEqual(
                    saved_alex["phone"],
                    "+49 30 98765432",
                )


    def test_rejects_directory_page_before_company_is_saved(self):
        home_url = "https://directory.example.com/"

        directory_html = """
            <html>
            <head><title>Largest Companies by Revenue</title></head>
            <body><h1>Largest Companies by Revenue</h1></body>
            </html>
        """

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)

            with patch.object(database, "DB_FILE", temp_path / "test.db"), \
                 patch.object(database, "DATA_DIR", temp_path):
                database.initialize_database()

                with patch(
                    "crawler.fetch_live_page",
                    return_value=directory_html,
                ):
                    with self.assertRaisesRegex(
                        ValueError,
                        "Rejected directory",
                    ):
                        crawl_live_company(home_url)

                with database.database_session() as conn:
                    count = conn.execute(
                        "SELECT COUNT(*) FROM companies"
                    ).fetchone()[0]

                self.assertEqual(count, 0)


class DecisionMakerExtractionTests(unittest.TestCase):

    def test_extracts_html_profile_with_department_and_phone(self):
        html = """
        <div class="team-member">
            <h2>Alex Example</h2>
            <p>Chief Executive Officer</p>
            <p>alex@example.com</p>
            <p>Phone: +1 415 555 0100</p>
        </div>
        """

        people = extract_people(
            BeautifulSoup(html, "html.parser"),
            "https://example.com/team",
        )

        self.assertEqual(len(people), 1)
        self.assertEqual(people[0]["full_name"], "Alex Example")
        self.assertEqual(people[0]["department"], "Executive Leadership")
        self.assertIn("alex@example.com", people[0]["emails"])
        self.assertIn("+1 415 555 0100", people[0]["phones"])

    def test_extracts_json_ld_person_with_department_and_phone(self):
        html = """
        <script type="application/ld+json">
        {
            "@context": "https://schema.org",
            "@type": "Person",
            "name": "Jordan Example",
            "jobTitle": "Procurement Manager",
            "email": "jordan@example.com",
            "telephone": "+1 212 555 0100"
        }
        </script>
        """

        people = extract_people(
            BeautifulSoup(html, "html.parser"),
            "https://example.com/leadership",
        )

        self.assertEqual(len(people), 1)
        self.assertEqual(people[0]["full_name"], "Jordan Example")
        self.assertEqual(people[0]["job_title"], "Procurement Manager")
        self.assertEqual(people[0]["department"], "Procurement")
        self.assertIn("jordan@example.com", people[0]["emails"])
        self.assertIn("+1 212 555 0100", people[0]["phones"])


class DepartmentClassificationTests(unittest.TestCase):

    def test_classifies_expanded_departments(self):
        from crawler import classify_department

        cases = {
            "Strategic Sourcing Manager": "Procurement",
            "Vendor Management Director": "Procurement",
            "Supply Chain Director": "Supply Chain & Logistics",
            "Warehouse Manager": "Supply Chain & Logistics",
            "Logistics Manager": "Supply Chain & Logistics",
            "Manufacturing Manager": "Operations",
            "Engineering Director": "Engineering & Maintenance",
            "Maintenance Manager": "Engineering & Maintenance",
            "Quality Assurance Manager": "Quality & Compliance",
            "Compliance Director": "Quality & Compliance",
            "Marketing Manager": "Marketing",
            "Customer Service Manager": "Customer Service",
            "General Counsel": "Legal",
            "Administrative Manager": "Administration",
            "Managing Partner": "Executive Leadership",
            "Regional Director": "Management",
        }

        for job_title, expected in cases.items():
            with self.subTest(job_title=job_title):
                self.assertEqual(
                    classify_department(job_title),
                    expected,
                )


class DirectoryDiscoveryIntegrationTests(unittest.TestCase):

    @patch("crawler.fetch_live_page")
    def test_crawls_leadership_and_department_directories(self, mock_fetch):
        base = "https://fictional-example.com"

        pages = {
            base: """
                <h1>Fictional Example Manufacturing</h1>
                <a href="/leadership">Leadership</a>
                <a href="/executives">Executives</a>
                <a href="/procurement">Procurement</a>
                <a href="/purchasing">Purchasing</a>
                <a href="/operations">Operations</a>
                <a href="/manufacturing">Manufacturing</a>
            """,
            base + "/leadership": """
                <div class="team-member">
                    <h2>Alex Example</h2>
                    <p>Chief Executive Officer</p>
                    <p>alex@example.com</p>
                </div>
            """,
            base + "/executives": """
                <div class="team-member">
                    <h2>Casey Example</h2>
                    <p>Chief Financial Officer</p>
                    <p>casey@example.com</p>
                </div>
            """,
            base + "/procurement": """
                <div class="team-member">
                    <h2>Jordan Example</h2>
                    <p>Procurement Director</p>
                    <p>jordan@example.com</p>
                </div>
            """,
            base + "/purchasing": """
                <div class="team-member">
                    <h2>Riley Example</h2>
                    <p>Purchasing Manager</p>
                    <p>riley@example.com</p>
                </div>
            """,
            base + "/operations": """
                <div class="team-member">
                    <h2>Taylor Example</h2>
                    <p>Operations Manager</p>
                    <p>taylor@example.com</p>
                </div>
            """,
            base + "/manufacturing": """
                <div class="team-member">
                    <h2>Morgan Example</h2>
                    <p>Manufacturing Director</p>
                    <p>morgan@example.com</p>
                </div>
            """,
        }

        mock_fetch.side_effect = (
            lambda url, expected_domain, max_bytes=1_000_000: pages[url]
        )

        company = crawl_live_company(base)

        people = {
            person["full_name"]: person
            for person in company["people"]
        }

        self.assertEqual(
            set(people),
            {
                "Alex Example",
                "Casey Example",
                "Jordan Example",
                "Riley Example",
                "Taylor Example",
                "Morgan Example",
            },
        )

        expected_departments = {
            "Alex Example": "Executive Leadership",
            "Casey Example": "Finance",
            "Jordan Example": "Procurement",
            "Riley Example": "Procurement",
            "Taylor Example": "Operations",
            "Morgan Example": "Operations",
        }

        for name, department in expected_departments.items():
            with self.subTest(name=name):
                self.assertEqual(people[name]["department"], department)

        self.assertEqual(
            people["Riley Example"]["source_url"],
            base + "/purchasing",
        )
        self.assertEqual(
            people["Morgan Example"]["source_url"],
            base + "/manufacturing",
        )

        all_emails = {
            email
            for person in people.values()
            for email in person["emails"]
        }

        self.assertEqual(
            all_emails,
            {
                "alex@example.com",
                "casey@example.com",
                "jordan@example.com",
                "riley@example.com",
                "taylor@example.com",
                "morgan@example.com",
            },
        )


class PhoneNumberExtractionTests(unittest.TestCase):

    def test_accepts_genuine_international_phone_numbers(self):
        text = "Germany: +49 30 12345678. USA: +1 415 555 0100."
        phones = extract_phone_numbers(text)

        self.assertIn("+49 30 12345678", phones)
        self.assertIn("+1 415 555 0100", phones)

    def test_rejects_decimal_chart_values(self):
        text = "0.04142 0.00 0.13 5.88 0.21 1.32"

        self.assertEqual(extract_phone_numbers(text), [])


class TelLinkExtractionTests(unittest.TestCase):

    def test_extracts_phone_numbers_from_tel_links(self):
        soup = BeautifulSoup(
            '<a href="tel:+64 9 123 4567">Call us</a>'
            '<a href="TEL:+1-415-555-0100">Office</a>',
            "lxml",
        )

        phones = extract_tel_links(soup)

        self.assertIn("+64 9 123 4567", phones)
        self.assertIn("+1-415-555-0100", phones)

    def test_ignores_invalid_short_tel_links(self):
        soup = BeautifulSoup(
            '<a href="tel:123">Invalid</a>'
            '<a href="https://example.com">Website</a>',
            "lxml",
        )

        self.assertEqual(extract_tel_links(soup), [])


class CompanyPageQualityTests(unittest.TestCase):

    def test_rejects_company_ranking_pages(self):
        titles = (
            "Largest Companies by Revenue",
            "Top 25 Companies",
            "Company Registry",
            "Companies by Market Capitalization",
        )

        for title in titles:
            with self.subTest(title=title):
                soup = BeautifulSoup(
                    f"<html><head><title>{title}</title></head>"
                    f"<body><h1>{title}</h1></body></html>",
                    "lxml",
                )
                self.assertTrue(is_directory_or_ranking_page(soup))

    def test_rejects_directory_language_in_main_content(self):
        soup = BeautifulSoup(
            """
            <html>
            <head><title>Business Information</title></head>
            <body>
                <h1>Find verified suppliers</h1>
                <main>
                    Browse our business directory of registered companies.
                    Search company profiles and business listings.
                </main>
            </body>
            </html>
            """,
            "lxml",
        )

        self.assertTrue(is_directory_or_ranking_page(soup))

    def test_rejects_table_listing_multiple_companies(self):
        soup = BeautifulSoup(
            """
            <html>
            <head><title>Business Information</title></head>
            <body>
                <h1>Company information</h1>
                <table>
                    <tr><th>Company name</th><th>Industry</th></tr>
                    <tr><td>Alpha Manufacturing</td><td>Industrial</td></tr>
                    <tr><td>Beta Engineering</td><td>Engineering</td></tr>
                    <tr><td>Gamma Industries</td><td>Manufacturing</td></tr>
                </table>
            </body>
            </html>
            """,
            "lxml",
        )

        self.assertTrue(is_directory_or_ranking_page(soup))

    def test_accepts_genuine_manufacturing_company(self):
        soup = BeautifulSoup(
            "<html><head><title>Example Manufacturing</title></head>"
            "<body><h1>Example Manufacturing</h1></body></html>",
            "lxml",
        )

        self.assertFalse(is_directory_or_ranking_page(soup))
