import shutil
import sqlite3
from pathlib import Path
from file_naming import timestamped_path

BASE_DIR = Path(__file__).resolve().parent
BACKUP_DIR = BASE_DIR / "backups"
DB_FILE = BASE_DIR / "data" / "companies.db"


def backup_file(source):
    source = Path(source)

    if not source.is_absolute():
        source = BASE_DIR / source

    if not source.is_file():
        raise FileNotFoundError(f"Backup source not found: {source}")

    destination = timestamped_path(
        BACKUP_DIR,
        source.stem,
        source.suffix.lstrip("."),
    )

    shutil.copy2(source, destination)

    return destination



def backup_database():
    if not DB_FILE.is_file():
        raise FileNotFoundError(f"Database not found: {DB_FILE}")

    destination = timestamped_path(
        BACKUP_DIR,
        "companies_database",
        "db",
    )

    try:
        with sqlite3.connect(DB_FILE) as source_conn:
            with sqlite3.connect(destination) as backup_conn:
                source_conn.backup(backup_conn)
    except Exception:
        if destination.exists():
            destination.unlink()
        raise

    print(f"Database backup created: {destination}")
    return destination


if __name__ == "__main__":
    print("Backup manager ready.")
