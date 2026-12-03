import csv
import sqlite3
from pathlib import Path
from discovery import normalize_url, is_blocked_domain
from openpyxl import Workbook
from file_naming import timestamped_path

BASE_DIR = Path(__file__).resolve().parent
DB_FILE = BASE_DIR / "data" / "companies.db"
EXPORT_DIR = BASE_DIR / "exports"


def fetch_table(table_name):
    allowed_tables = {"companies", "people"}

    if table_name not in allowed_tables:
        raise ValueError("Unsupported export table")

    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            f"SELECT * FROM {table_name} ORDER BY id"
        ).fetchall()

    return [dict(row) for row in rows]


def export_csv(table_name):
    rows = fetch_table(table_name)

    if not rows:
        print(f"No {table_name} records to export.")
        return None

    output = timestamped_path(
        EXPORT_DIR,
        table_name,
        "csv",
    )

    with output.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    print(f"Exported: {output}")
    return output


def fetch_decision_makers():
    """Fetch named professional contacts with their company details."""
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("""
            SELECT
                c.company_name,
                c.website,
                c.country,
                c.industry,
                p.full_name,
                p.job_title,
                p.department,
                p.email,
                p.email_status,
                p.phone,
                p.source_url
            FROM people AS p
            JOIN companies AS c ON c.id = p.company_id
            WHERE p.person_type IN ('executive', 'hunter_contact')
              AND TRIM(COALESCE(p.full_name, '')) != ''
            ORDER BY c.company_name, p.full_name
        """).fetchall()

    return [dict(row) for row in rows]


def export_excel():
    workbook = Workbook()
    workbook.remove(workbook.active)

    for table_name in ("companies", "people"):
        rows = fetch_table(table_name)
        sheet = workbook.create_sheet(title=table_name)

        if not rows:
            sheet.append(["No records"])
            continue

        sheet.append(list(rows[0].keys()))

        for row in rows:
            sheet.append(list(row.values()))

        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions

    decision_rows = fetch_decision_makers()
    sheet = workbook.create_sheet(title="decision_makers")

    if decision_rows:
        sheet.append(list(decision_rows[0].keys()))
        for row in decision_rows:
            sheet.append(list(row.values()))
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
    else:
        sheet.append(["No named decision-makers found"])

    output = timestamped_path(
        EXPORT_DIR,
        "company_leads",
        "xlsx",
    )

    workbook.save(output)
    print(f"Exported: {output}")
    return output




def export_company_urls_txt():
    """Export all discovered and saved company website URLs."""
    urls = set()

    discovered_file = BASE_DIR / "data" / "discovered_urls.txt"

    if discovered_file.exists():
        discovered_text = discovered_file.read_text(encoding="utf-8")
        discovered_text = discovered_text.replace(r"\\n", "\\n")

        for line in discovered_text.splitlines():
            normalized = normalize_url(line.strip())
            if normalized and not is_blocked_domain(normalized):
                urls.add(normalized)

    rows = fetch_table("companies")

    for row in rows:
        website = str(row.get("website") or "").strip()
        normalized = normalize_url(website)

        if normalized and not is_blocked_domain(normalized):
            urls.add(normalized)

    urls = sorted(urls)

    if not urls:
        print("No discovered or saved company URLs to export.")
        return None

    output = timestamped_path(
        EXPORT_DIR,
        "company_website_urls",
        "txt",
    )

    with output.open("w", encoding="utf-8") as file:
        file.write("\n".join(urls) + "\n")

    print(f"Exported {len(urls)} unique URLs: {output}")
    return output



def export_all():
    export_csv("companies")
    export_csv("people")
    export_excel()
    export_company_urls_txt()


if __name__ == "__main__":
    export_all()
