import sqlite3
from pathlib import Path
from contextlib import contextmanager

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_FILE = DATA_DIR / "companies.db"


def get_connection():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_FILE, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")

    return conn


@contextmanager
def database_session():
    conn = get_connection()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def initialize_database():
    with database_session() as conn:

        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = FULL")

        conn.executescript("""
        CREATE TABLE IF NOT EXISTS companies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT NOT NULL,
            domain TEXT NOT NULL UNIQUE,
            website TEXT,
            country TEXT,
            country_confidence TEXT,
            industry TEXT,
            address TEXT,
            contact_page TEXT,
            staff_directory TEXT,
            description TEXT,
            website_status TEXT DEFAULT 'pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS people (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL,
            full_name TEXT,
            job_title TEXT,
            department TEXT,
            person_type TEXT,
            email TEXT,
            email_status TEXT DEFAULT 'untested',
            phone TEXT,
            source_url TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (company_id)
                REFERENCES companies(id) ON DELETE CASCADE
        );

        CREATE UNIQUE INDEX IF NOT EXISTS unique_company_person_email
        ON people(company_id, email)
        WHERE email IS NOT NULL AND email != '';

        CREATE TABLE IF NOT EXISTS scans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_name TEXT,
            country TEXT,
            industry TEXT,
            status TEXT DEFAULT 'created',
            config_json TEXT,
            checkpoint_json TEXT,
            started_at TEXT,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            finished_at TEXT
        );

        CREATE TABLE IF NOT EXISTS scan_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_id INTEGER NOT NULL,
            task_type TEXT NOT NULL,
            task_value TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            attempts INTEGER DEFAULT 0,
            last_error TEXT,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (scan_id)
                REFERENCES scans(id) ON DELETE CASCADE,
            UNIQUE(scan_id, task_type, task_value)
        );

        CREATE TABLE IF NOT EXISTS discovery_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL,
            source_type TEXT,
            source_url TEXT NOT NULL,
            search_query TEXT,
            discovered_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (company_id)
                REFERENCES companies(id) ON DELETE CASCADE,
            UNIQUE(company_id, source_url)
        );

        CREATE TABLE IF NOT EXISTS api_usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            provider TEXT NOT NULL,
            operation TEXT,
            credits_used INTEGER DEFAULT 0,
            recorded_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_companies_country
        ON companies(country);

        CREATE INDEX IF NOT EXISTS idx_companies_industry
        ON companies(industry);

        CREATE INDEX IF NOT EXISTS idx_people_job_title
        ON people(job_title);

        CREATE INDEX IF NOT EXISTS idx_scan_tasks_status
        ON scan_tasks(scan_id, status);
        """)

    print("Database initialized successfully.")
    print(f"Database location: {DB_FILE}")


if __name__ == "__main__":
    initialize_database()
