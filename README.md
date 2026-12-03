# Company Leads Extractor

A Python-based company research and business-data automation system for discovering company websites, identifying publicly listed professional decision-makers, extracting business contact information, enriching company records, and exporting structured research data.

## Overview

The system organizes company research into a searchable SQLite database. Its primary objectives are to identify:

- Companies and their official websites.
- Named decision-makers and publicly listed job titles.
- Departments such as leadership, procurement, operations, and manufacturing.
- Publicly listed professional business email addresses and telephone numbers.
- Additional company information from supported public data providers.

The project prioritizes company-published and professional business information. It does not intentionally generate guessed personal email addresses.

## Features

- Company discovery through Serper and Brave integrations.
- URL normalization, validation, and domain filtering.
- Multi-page company website crawling.
- Extraction of names, job titles, departments, emails, and telephone numbers.
- HTML profile and JSON-LD Person extraction.
- Company enrichment through Wikidata, SEC EDGAR, Companies House, GLEIF, and U.S. Census data.
- SQLite storage and duplicate prevention.
- Scan task tracking, recovery, and resumption.
- Database backup support.
- CSV and Excel exports.
- Mock discovery mode for safer development and testing.

## Technology

- Python
- SQLite
- Requests
- Beautiful Soup
- OpenPyXL
- python-dotenv
- phonenumbers
- unittest

## Installation

Clone the repository:

    git clone YOUR_GITHUB_REPOSITORY_URL
    cd company-leads-extractor

Create and activate a virtual environment:

    python3 -m venv .venv
    source .venv/bin/activate

Install dependencies:

    python -m pip install --upgrade pip
    pip install -r requirements.txt

Create your local configuration:

    cp .env.example .env

Edit `.env` locally if you need provider credentials. Never commit this file or publish API keys.

## Configuration and safety

The recommended development settings are:

    DISCOVERY_MODE=mock
    LIVE_API_APPROVED=false
    COMPANY_ENRICHMENT_ENABLED=true

Live discovery requires explicit configuration and approval. Review provider requirements, rate limits, and possible costs before enabling it. Keep mock mode enabled for routine development and testing.

## Running the application

Start the command-line interface:

    python scan_cli.py

The menu supports scan status, recovery, resumption, safe completion, new scans, and data exports.

## Company enrichment

Preview enrichment without applying changes:

    python company_enrichment.py --provider both --limit 10

Supported providers include `wikidata`, `sec`, `companies_house`, `gleif`, and `both`.

Apply changes only when explicitly intended:

    python company_enrichment.py --provider both --limit 10 --apply

Retrieve U.S. Census business statistics:

    python company_enrichment.py --census

## Testing

Run the automated tests:

    python -m unittest discover -s tests -v

The current development checkpoint passed 49 tests using Python's built-in unittest framework.

## Data protection and responsible use

- Use company-published and professional business information.
- Respect website terms, access restrictions, and applicable privacy laws.
- Do not use guessed personal contact information.
- Keep API credentials and private configuration outside version control.
- Use mock mode for development and automated testing.
- Obtain explicit approval before enabling live API usage.
- Protect local databases and generated exports.

## Development status

This is an actively developed project. The current recorded test checkpoint is 49 passing tests. Live integrations and production deployment should be independently verified before operational use.

## Focus areas

Python Development · Automation Engineering · Backend Systems · Web Data Extraction · Database Management · API Integration
