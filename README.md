# Company Leads Extractor

**Python Developer | Automation Engineer | Backend & Web Data Systems**

A Python-powered business research and data automation system designed to discover companies, identify publicly listed professional decision-makers, extract business contact information, enrich company records, and organize research data in a structured database.

[View Repository](https://github.com/prowrk/company-leads-extractor)

## Project Overview

Company Leads Extractor automates parts of the company research process by collecting and organizing publicly available business information.

Its primary objective is to help identify:

- Companies and their official websites.
- Named company decision-makers and their professional job titles.
- Relevant departments, including leadership, procurement, operations, and manufacturing.
- Publicly listed professional business email addresses and telephone numbers.
- Additional company information from supported public data providers.

The system stores research results in a searchable SQLite database, helping organize company information and reduce repetitive manual research.

## Key Features

### Company Discovery
- Company website discovery through Serper and Brave integrations.
- Search URL normalization and validation.
- Domain filtering and duplicate prevention.
- Configurable mock discovery for development and testing.

### Decision-Maker Extraction
- Multi-page company website crawling.
- Extraction of publicly listed names and job titles.
- Department classification.
- Professional email and telephone number extraction.
- HTML profile and JSON-LD Person data extraction.

### Company Data Enrichment

Supported data sources include:

- Wikidata
- SEC EDGAR
- Companies House
- GLEIF
- U.S. Census business statistics

### Backend and Data Management
- SQLite database storage.
- Duplicate prevention.
- Scan task tracking and recovery.
- Interrupted scan resumption.
- Database backup support.
- CSV and Excel exports.

## Technology Stack

| Area | Technologies |
|---|---|
| Programming | Python |
| Database | SQLite |
| Web extraction | Requests, Beautiful Soup |
| Data processing | OpenPyXL |
| Configuration | python-dotenv |
| Phone processing | phonenumbers |
| Testing | unittest |
| External data | Public APIs and data providers |

## System Workflow

1. **Discovery:** Generate company research queries and discover relevant websites.
2. **Validation:** Normalize URLs and filter unsuitable domains.
3. **Crawling:** Visit relevant company website pages.
4. **Extraction:** Identify publicly listed professional contacts and company information.
5. **Enrichment:** Retrieve additional company information from supported providers.
6. **Storage:** Organize records in SQLite.
7. **Export:** Produce structured CSV and Excel reports.

## Installation

Clone the repository:

    git clone https://github.com/prowrk/company-leads-extractor.git
    cd company-leads-extractor

Create a virtual environment:

    python3 -m venv .venv
    source .venv/bin/activate

Install dependencies:

    python -m pip install --upgrade pip
    pip install -r requirements.txt

Create your local configuration:

    cp .env.example .env

Edit `.env` locally if provider credentials are required.

**Never commit `.env` or publish API keys.**

## Configuration and Safety

The recommended development configuration is:

    DISCOVERY_MODE=mock
    LIVE_API_APPROVED=false
    COMPANY_ENRICHMENT_ENABLED=true

Mock mode is the default for safer development and testing.

Live discovery requires explicit configuration and approval. Before enabling external API integrations, review provider terms, rate limits, usage restrictions, and possible costs.

## Running the Application

Start the command-line interface:

    python scan_cli.py

The CLI supports:

- Viewing scan status.
- Recovering interrupted scans.
- Resuming paused scans.
- Safely completing scans.
- Creating new scans.
- Exporting company and contact records.

## Company Enrichment

Preview enrichment without applying database changes:

    python company_enrichment.py --provider both --limit 10

Supported providers:

    wikidata
    sec
    companies_house
    gleif
    both

Apply enrichment changes explicitly:

    python company_enrichment.py --provider both --limit 10 --apply

Retrieve U.S. Census business statistics:

    python company_enrichment.py --census

## Automated Testing

Run the test suite:

    python -m unittest discover -s tests -v

The latest recorded development checkpoint passed **49 automated tests** using Python's built-in unittest framework.

Tests cover areas including:

- Company discovery.
- Website crawling and extraction.
- Data storage.
- Company enrichment.
- Scan management and recovery.
- Export functionality.
- Backup management.

## Responsible Data Use

This project is designed around publicly available professional business information.

Its operating principles include:

- Prioritize company-published and professional business contact information.
- Do not intentionally generate guessed personal email addresses.
- Respect website terms, access restrictions, and applicable privacy laws.
- Protect API credentials and local database files.
- Use mock mode during development and testing.
- Obtain explicit approval before enabling live API usage.

## Development Status

Company Leads Extractor is an actively developed Python automation project.

The repository includes its application modules, test suite, sample website fixtures, configuration template, and documentation.

Live integrations and production deployment require independent verification.

## Professional Focus

**Python Development · Automation Engineering · Backend Systems · Web Data Extraction · Database Management · API Integration · Business Research Automation**
