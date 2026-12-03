"""Company scanning workflow with guarded mock and live modes."""

import json
from pathlib import Path

from crawler import crawl_local_company, crawl_live_company
from backup_manager import backup_database
from storage import save_company
from scan_manager import (
    create_scan,
    add_scan_tasks,
    get_pending_tasks,
    get_scan_status,
    update_task_status,
    start_autosave,
    save_checkpoint,
    finish_scan,
)
from discovery import DISCOVERY_MODE, LIVE_API_APPROVED, discover_urls
from keyword_generator import generate_keywords, save_keywords


FIXTURE_URL = "https://example-manufacturer.com.au"
MAX_ENRICHED_COMPANIES_PER_SCAN = 10


def reserve_enrichment_slot(scan_id, task_id):
    """Reserve one persistent enrichment slot for a live website task."""
    status = get_scan_status(scan_id)
    checkpoint = json.loads(status["checkpoint_json"] or "{}")
    reserved = checkpoint.get("enrichment_reserved_task_ids", [])

    if task_id in reserved:
        return True

    if len(reserved) >= MAX_ENRICHED_COMPANIES_PER_SCAN:
        return False

    reserved.append(task_id)
    checkpoint["enrichment_reserved_task_ids"] = reserved
    checkpoint["enrichment_slots_reserved"] = len(reserved)
    save_checkpoint(scan_id, checkpoint)
    return True


def check_scan_mode():
    if DISCOVERY_MODE == "live" and LIVE_API_APPROVED:
        return "live"

    if DISCOVERY_MODE == "mock":
        return "mock"

    raise RuntimeError(
        "Scanning is disabled. Check DISCOVERY_MODE and LIVE_API_APPROVED."
    )


def process_live_website_task(scan_id, task_id, country, industry):
    """Crawl, save, and safely enrich one approved public company website."""

    if check_scan_mode() != "live":
        raise RuntimeError("Live crawling requires approved live mode.")

    task = next(
        (item for item in get_pending_tasks(scan_id, limit=500)
         if item["id"] == task_id),
        None,
    )
    if task is None:
        raise ValueError(f"Pending task {task_id} was not found.")

    website = task["task_value"].strip()
    update_task_status(task_id, "processing")

    try:
        enrichment_slot_reserved = reserve_enrichment_slot(scan_id, task_id)

        company = crawl_live_company(website)
        company_id = save_company(
            company, website, country=country, industry=industry
        )

        if enrichment_slot_reserved:
            try:
                from company_enrichment import enrich_company_by_id
                enrich_company_by_id(company_id)
            except Exception as error:
                print(
                    f"Enrichment failed; website result remains saved: "
                    f"{website} | {error}"
                )
        else:
            print(
                "Enrichment limit reached for this scan; "
                "website saved without enrichment."
            )

        update_task_status(task_id, "completed")

        status = get_scan_status(scan_id)
        checkpoint = json.loads(status["checkpoint_json"] or "{}")
        checkpoint.update({
            "stage": "live_crawl_completed",
            "last_task_id": task_id,
            "last_company_id": company_id,
            "autosave": True,
        })
        save_checkpoint(scan_id, checkpoint)

        print("Saved:", company.get("company_name"), "| Company ID:", company_id)
        return company_id

    except Exception as error:
        update_task_status(task_id, "failed", str(error))
        raise


def process_local_fixture_task(scan_id, task_id, country, industry):
    """Process the approved local mock fixture without internet access."""

    if check_scan_mode() != "mock":
        raise RuntimeError("Local fixture processing requires mock mode.")

    task = next(
        (item for item in get_pending_tasks(scan_id, limit=500)
         if item["id"] == task_id),
        None,
    )
    if task is None:
        raise ValueError(f"Pending task {task_id} was not found.")

    if task["task_value"].rstrip("/") != FIXTURE_URL:
        raise ValueError("Safety stop: URL is not the approved local fixture.")

    fixture_directory = (
        Path(__file__).resolve().parent
        / "data" / "test" / "websites" / "sample-manufacturer"
    )

    update_task_status(task_id, "processing")

    try:
        company = crawl_local_company(fixture_directory)
        company_id = save_company(
            company, FIXTURE_URL, country=country, industry=industry
        )

        update_task_status(task_id, "completed")

        status = get_scan_status(scan_id)
        checkpoint = json.loads(status["checkpoint_json"] or "{}")
        checkpoint.update({
            "stage": "local_fixture_crawl_completed",
            "last_task_id": task_id,
            "last_company_id": company_id,
            "autosave": True,
        })
        save_checkpoint(scan_id, checkpoint)

        print("Saved:", company.get("company_name"), "| Company ID:", company_id)
        return company_id

    except Exception as error:
        update_task_status(task_id, "failed", str(error))
        raise


def resume_pending_tasks(scan_id, country, industry):
    """Resume pending tasks using the currently configured scan mode."""

    mode = check_scan_mode()
    scan = get_scan_status(scan_id)

    if scan is None:
        raise ValueError(f"Scan {scan_id} was not found.")

    try:
        saved_config = json.loads(scan.get("config_json") or "{}")
    except (json.JSONDecodeError, TypeError):
        saved_config = {}

    saved_mode = saved_config.get("mode")
    if saved_mode not in ("mock", "live"):
        raise RuntimeError(
            f"Scan {scan_id} has no saved mode. Refusing to resume it."
        )

    if saved_mode != mode:
        raise RuntimeError(
            f"Scan {scan_id} was created in {saved_mode} mode. "
            f"Current mode is {mode}; refusing to resume."
        )

    start_autosave(scan_id)
    processed = 0
    failed = 0

    while True:
        tasks = get_pending_tasks(scan_id, limit=500)
        if not tasks:
            break

        for task in tasks:
            website = task["task_value"].strip()

            if mode == "mock":
                if website.rstrip("/") != FIXTURE_URL:
                    update_task_status(
                        task["id"], "skipped",
                        error="Not approved for local mock processing.",
                    )
                    continue

                process_local_fixture_task(
                    scan_id, task["id"], country, industry
                )
            else:
                try:
                    process_live_website_task(
                        scan_id, task["id"], country, industry
                    )
                    processed += 1
                except Exception as error:
                    failed += 1
                    print(f"Website failed; continuing: {website} | {error}")
                continue

            processed += 1

    finish_scan(scan_id)
    print(f"Scan finished. Successful: {processed} | Failed: {failed}")
    return processed


def start_scan(country, industry, custom_keywords=None):
    """Create, discover and process a scan in the configured mode."""

    mode = check_scan_mode()

    backup_path = backup_database()
    print("Pre-scan database backup:", backup_path)

    scan_id = create_scan(country, industry, f"{country} - {industry}", mode=mode)
    start_autosave(scan_id)

    try:
        queries = generate_keywords(
            country, industry, custom_keywords=custom_keywords
        )
        save_keywords(queries)

        save_checkpoint(scan_id, {
            "stage": "discovery",
            "autosave": True,
            "keywords_generated": len(queries),
        })

        print("Scan ID:", scan_id)
        print("Mode:", mode)
        print("Country:", country)
        print("Industry:", industry)
        print("Keywords generated:", len(queries))

        websites = discover_urls(queries)
        tasks_added = add_scan_tasks(scan_id, websites)

        save_checkpoint(scan_id, {
            "stage": "discovery_completed",
            "autosave": True,
            "keywords_generated": len(queries),
            "websites_discovered": len(websites),
            "tasks_added": tasks_added,
        })

        print("Websites discovered:", len(websites))
        print("Tasks queued:", tasks_added)

        processed = resume_pending_tasks(scan_id, country, industry)
        print("Scan finished. Tasks processed:", processed)
        print("Saved results are available in the database and exports.")

        return scan_id

    except Exception as error:
        save_checkpoint(scan_id, {
            "stage": "scan_error",
            "autosave": True,
            "error": str(error),
        })
        raise


if __name__ == "__main__":
    print("Use python scan_cli.py to start or recover a scan.")
