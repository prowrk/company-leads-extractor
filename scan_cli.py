"""Safe command-line controls for the Company Leads Extractor."""

import json

from scan_manager import (
    get_scan_status,
    resume_interrupted_scans,
    continue_scan,
    finish_scan,
    start_autosave,
)
from scan_runner import start_scan, resume_pending_tasks, check_scan_mode
from export_manager import export_all
from backup_manager import backup_database
from keyword_generator import COUNTRIES, INDUSTRIES
from database import database_session


def show_status():
    scan_id = input("Scan ID: ").strip()
    if not scan_id.isdigit():
        print("Please enter a numeric scan ID.")
        return

    scan = get_scan_status(int(scan_id))
    if scan is None:
        print("Scan not found.")
        return

    print("\nScan:", scan["id"])
    print("Name:", scan.get("scan_name"))
    print("Status:", scan.get("status"))
    print("Country:", scan.get("country"))
    print("Industry:", scan.get("industry"))
    print("Task counts:", scan.get("task_counts", {}))
    print("Checkpoint:", scan.get("checkpoint_json"))


def recover_scans():
    print("\nRecovery pauses scans marked running and resets processing tasks.")
    print("Use only after the previous scan process has stopped.")
    confirm = input("Proceed? Type YES: ").strip()

    if confirm != "YES":
        print("Recovery cancelled.")
        return

    try:
        backup_path = backup_database()
        print("Pre-recovery database backup:", backup_path)
    except Exception as error:
        print("Recovery cancelled because database backup failed:", error)
        return

    interrupted = resume_interrupted_scans()

    if not interrupted:
        print("No interrupted scans found.")
        return

    for scan in interrupted:
        print(
            f"- ID {scan['id']}: {scan.get('scan_name')} "
            f"({scan.get('country')} / {scan.get('industry')})"
        )


def resume_scan():
    scan_id = input("Paused scan ID: ").strip()

    if not scan_id.isdigit():
        print("Please enter a numeric scan ID.")
        return

    scan_id = int(scan_id)
    scan = get_scan_status(scan_id)

    if scan is None:
        print("Scan not found.")
        return

    try:
        current_mode = check_scan_mode()
        saved_config = json.loads(scan.get("config_json") or "{}")
        saved_mode = saved_config.get("mode")
    except Exception as error:
        print("Resume cancelled; could not verify scan mode:", error)
        return

    if saved_mode not in ("mock", "live") or saved_mode != current_mode:
        print(
            f"Resume cancelled. Saved mode: {saved_mode}; "
            f"current mode: {current_mode}. Scan remains paused."
        )
        return

    if not continue_scan(scan_id):
        print("Could not resume. Check that the scan is paused.")
        return

    try:
        resume_pending_tasks(
            scan_id,
            scan.get("country"),
            scan.get("industry"),
        )
    except Exception as error:
        print(f"Scan {scan_id} stopped during resume:", error)


def finish_scan_safely():
    scan_id = input("Scan ID to finish: ").strip()

    if not scan_id.isdigit():
        print("Please enter a numeric scan ID.")
        return

    try:
        finish_scan(int(scan_id))
        print("Scan marked completed.")
    except (ValueError, RuntimeError) as error:
        print("Scan was not completed:", error)


def create_mock_scan():
    print("\n=== SELECT COUNTRY ===")
    for number, country_name in enumerate(COUNTRIES, start=1):
        print(f"{number}. {country_name}")

    choice = input("Choose country number: ").strip()

    if not choice.isdigit() or not 1 <= int(choice) <= len(COUNTRIES):
        print("Invalid country number.")
        return

    country = COUNTRIES[int(choice) - 1]
    print("Selected country:", country)

    print("\n=== SELECT INDUSTRY ===")
    available_industries = list(INDUSTRIES.keys())

    for number, industry_name in enumerate(available_industries, start=1):
        print(f"{number}. {industry_name}")

    industry_choice = input("Choose industry number: ").strip()

    if (
        not industry_choice.isdigit()
        or not 1 <= int(industry_choice) <= len(available_industries)
    ):
        print("Invalid industry number.")
        return

    industry = available_industries[int(industry_choice) - 1]
    print("Selected industry:", industry)

    scan_id = start_scan(country, industry)
    print("Created scan ID:", scan_id)



def export_results():
    print("\nExporting companies and contacts...")
    try:
        export_all()
        print("Export process finished.")
    except Exception as error:
        print("Export failed:", error)


def recover_on_startup():
    """Automatically recover scans left running by an interrupted session."""

    with database_session() as conn:
        running = conn.execute(
            """
            SELECT id, scan_name, country, industry
            FROM scans
            WHERE status = 'running'
            ORDER BY id
            """
        ).fetchall()

    if not running:
        print("Startup check: no interrupted scans found.")
        return

    try:
        backup_path = backup_database()
        print("Startup recovery backup:", backup_path)
    except Exception as error:
        print("Automatic recovery stopped because backup failed:", error)
        return

    interrupted = resume_interrupted_scans()

    for scan in interrupted:
        scan_id = scan["id"]
        print(f"Automatically recovering scan {scan_id}: {scan.get('scan_name')}")

        if not continue_scan(scan_id):
            print(f"Could not restart scan {scan_id}.")
            continue

        try:
            resume_pending_tasks(
                scan_id,
                scan.get("country"),
                scan.get("industry"),
            )
        except Exception as error:
            print(f"Recovery of scan {scan_id} stopped:", error)


def main():
    print("Startup check: automatic scan recovery is disabled.")

    while True:
        print("\n=== Company Leads Extractor ===")
        print("1. View scan status")
        print("2. Recover interrupted scans")
        print("3. Resume a paused scan")
        print("4. Finish a scan safely")
        print("5. Create a new scan (configured mode)")
        print("6. Export companies and contacts")
        print("0. Exit")

        choice = input("Choose an option: ").strip()

        if choice == "1":
            show_status()
        elif choice == "2":
            recover_scans()
        elif choice == "3":
            resume_scan()
        elif choice == "4":
            finish_scan_safely()
        elif choice == "5":
            create_mock_scan()
        elif choice == "6":
            export_results()
        elif choice == "0":
            print("Exiting.")
            break
        else:
            print("Invalid choice.")


if __name__ == "__main__":
    main()
