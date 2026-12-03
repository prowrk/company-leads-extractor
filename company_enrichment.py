import os
from pathlib import Path
import requests
from dotenv import load_dotenv

from database import database_session
from api_providers import wikidata, sec_edgar, companies_house, census, gleif

load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")


PROVIDERS = {
    "wikidata": wikidata.lookup_company,
    "sec": sec_edgar.lookup_company,
    "companies_house": companies_house.lookup_company,
    "gleif": gleif.lookup_company,
}


def _record_usage(provider, operation):
    with database_session() as conn:
        conn.execute(
            """
            INSERT INTO api_usage (provider, operation, credits_used)
            VALUES (?, ?, 0)
            """,
            (provider, operation),
        )


def enrich_existing_companies(provider="both", limit=None, apply=False):
    if os.getenv("COMPANY_ENRICHMENT_ENABLED", "false").lower() != "true":
        raise RuntimeError(
            "Company enrichment is disabled. Set "
            "COMPANY_ENRICHMENT_ENABLED=true in .env to enable it."
        )

    selected = list(PROVIDERS) if provider == "both" else [provider]
    if any(name not in PROVIDERS for name in selected):
        raise ValueError("Provider must be wikidata, sec, companies_house, gleif, or both.")

    with database_session() as conn:
        sql = """
            SELECT id, company_name, domain, website, country,
                   industry, address, description
            FROM companies
            ORDER BY id
        """
        rows = conn.execute(sql).fetchall()

    if limit:
        rows = rows[:limit]

    updated_count = 0
    for row in rows:
        current = dict(row)
        print(f"\nCompany: {current['company_name']} (ID {current['id']})")

        for name in selected:
            try:
                facts = PROVIDERS[name](current["company_name"])
                _record_usage(name, "company_lookup")
            except (requests.RequestException, RuntimeError) as exc:
                print(f"  {name}: lookup failed: {exc}")
                continue

            if not facts:
                print(f"  {name}: no exact-name match")
                continue

            changes = {}
            for field in ("website", "country", "industry", "address", "description"):
                new_value = (facts.get(field) or "").strip()
                old_value = (current.get(field) or "").strip()
                # Preserve existing values; fill blanks only.
                if new_value and not old_value:
                    changes[field] = new_value

            print(f"  {name}: exact-name match; {len(changes)} blank field(s) can be filled")
            if facts.get("source_url"):
                print(f"    Source: {facts['source_url']}")

            if apply and changes:
                assignments = ", ".join(f"{field} = ?" for field in changes)
                values = list(changes.values())
                values.extend([current["id"]])
                with database_session() as conn:
                    conn.execute(
                        f"""
                        UPDATE companies
                        SET {assignments}, updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                        """,
                        values,
                    )
                current.update(changes)
                updated_count += 1
                print(f"    Saved: {', '.join(changes)}")

    print("\n" + ("Saved" if apply else "Preview only") +
          f". Companies updated: {updated_count}")


def enrich_company_by_id(company_id):
    """Enrich one saved company using approved exact-name provider lookups."""
    if os.getenv("COMPANY_ENRICHMENT_ENABLED", "false").lower() != "true":
        raise RuntimeError("Company enrichment is disabled.")

    if (
        os.getenv("DISCOVERY_MODE", "mock").lower() != "live"
        or os.getenv("LIVE_API_APPROVED", "false").lower() != "true"
    ):
        raise RuntimeError("Live API approval is required for enrichment.")

    with database_session() as conn:
        row = conn.execute(
            """
            SELECT id, company_name, website, country, industry,
                   address, description
            FROM companies
            WHERE id = ?
            """,
            (company_id,),
        ).fetchone()

    if row is None:
        raise ValueError(f"Company ID {company_id} was not found.")

    current = dict(row)
    print(f"Enriching: {current['company_name']} (ID {company_id})")
    updated_fields = []

    for provider, lookup in PROVIDERS.items():
        try:
            facts = lookup(current["company_name"])
            _record_usage(provider, "company_lookup")
        except Exception as exc:
            print(f"  {provider}: lookup failed: {exc}")
            continue

        if not facts:
            print(f"  {provider}: no exact-name match")
            continue

        changes = {}
        for field in ("website", "country", "industry", "address", "description"):
            new_value = (facts.get(field) or "").strip()
            old_value = (current.get(field) or "").strip()
            if new_value and not old_value:
                changes[field] = new_value

        if changes:
            assignments = ", ".join(f"{field} = ?" for field in changes)
            values = list(changes.values()) + [company_id]
            with database_session() as conn:
                conn.execute(
                    f"""
                    UPDATE companies
                    SET {assignments}, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    values,
                )
            current.update(changes)
            updated_fields.extend(changes)
            print(f"  {provider}: saved {', '.join(changes)}")
        else:
            print(f"  {provider}: exact-name match; no blank fields to fill")

    return updated_fields


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Enrich company records or retrieve Census business statistics."
    )
    parser.add_argument("--provider", choices=["wikidata", "sec", "companies_house", "gleif", "both"], default="both")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Save new values. Without this flag, only preview results.",
    )
    parser.add_argument(
        "--census",
        action="store_true",
        help="Retrieve aggregate U.S. Census business statistics.",
    )
    parser.add_argument("--census-year", default="2022")
    parser.add_argument("--census-dataset", default="cbp")
    parser.add_argument(
        "--census-variables",
        default="NAME,ESTAB,EMP",
        help="Comma-separated Census variable names.",
    )
    parser.add_argument(
        "--census-geography",
        default="state:06",
        help="Census geography, default state:06 (California).",
    )
    args = parser.parse_args()

    if args.census:
        import json

        result = census.get_business_statistics(
            year=args.census_year,
            dataset=args.census_dataset,
            variables=[
                item.strip()
                for item in args.census_variables.split(",")
                if item.strip()
            ],
            geography=args.census_geography,
        )
        print(json.dumps(result, indent=2))
    else:
        enrich_existing_companies(
            provider=args.provider,
            limit=args.limit,
            apply=args.apply,
        )
