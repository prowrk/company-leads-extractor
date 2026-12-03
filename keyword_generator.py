from pathlib import Path

COUNTRIES = [
    "Australia",
    "New Zealand",
    "United Kingdom",
    "United States",
    "Canada",
    "Germany",
    "France",
    "India",
    "Singapore",
    "South Africa",
    "Ireland",
    "Netherlands",
    "Sweden",
    "Japan",
    "Worldwide",
]

INDUSTRIES = {
    "All industries": [
        "business companies",
        "registered companies",
        "private companies",
        "commercial businesses",
    ],
    "Technology": [
        "technology companies",
        "software companies",
        "IT companies",
        "technology service providers",
    ],
    "Construction": [
        "construction companies",
        "building contractors",
        "civil engineering companies",
        "commercial construction firms",
    ],
    "Manufacturing": [
        "manufacturing companies",
        "industrial manufacturers",
        "factory businesses",
        "manufacturing suppliers",
    ],
    "Logistics": [
        "logistics companies",
        "freight companies",
        "transport companies",
        "supply chain businesses",
    ],
    "Healthcare": [
        "healthcare companies",
        "medical equipment companies",
        "healthcare service providers",
    ],
    "Finance": [
        "financial services companies",
        "accounting firms",
        "financial consulting companies",
    ],
    "Retail": [
        "retail companies",
        "wholesale businesses",
        "retail suppliers",
    ],
}

EXECUTIVE_TERMS = [
    "CEO",
    "chief executive officer",
    "founder",
    "managing director",
    "company directors",
    "executive leadership team",
    "business owner",
    "company president",
    "general manager",
    "operations manager",
    "sales director",
    "procurement manager",
]

COMPANY_PAGE_TERMS = [
    "contact us",
    "contact page",
    "about us",
    "our team",
    "leadership team",
    "management team",
    "staff directory",
    "official website",
    "company website",
    "company profile",
    "about the company",
    "contact details",
    "our people",
]


def normalize_query(query):
    return " ".join(query.strip().split())


def generate_keywords(country, industry, custom_keywords=None):
    country_aliases = {
        "usa": "United States",
        "us": "United States",
        "united states of america": "United States",
        "uk": "United Kingdom",
        "uae": "United Arab Emirates",
    }

    country_input = country.strip()
    country = country_aliases.get(
        country_input.casefold(),
        next(
            (item for item in COUNTRIES
             if item.casefold() == country_input.casefold()),
            country_input,
        ),
    )

    if country not in COUNTRIES:
        raise ValueError(f"Unsupported country: {country}")

    industry_input = industry.strip()
    industry = next(
        (item for item in INDUSTRIES
         if item.casefold() == industry_input.casefold()),
        industry_input,
    )

    if industry not in INDUSTRIES:
        raise ValueError(f"Unsupported industry: {industry}")

    location = "" if country == "Worldwide" else country

    base_terms = INDUSTRIES[industry]

    queries = []

    for term in base_terms:
        queries.append(f"{term} {location}".strip())

        queries.append(
            f"{term} {location} contact us".strip()
        )

    for term in base_terms:
        for executive in EXECUTIVE_TERMS:
            queries.append(
                f"{term} {executive} {location}".strip()
            )

    for term in base_terms:
        for page in COMPANY_PAGE_TERMS:
            queries.append(
                f"{term} {page} {location}".strip()
            )

    if custom_keywords:
        for keyword in custom_keywords:
            keyword = normalize_query(keyword)

            if keyword:
                queries.append(
                    f"{keyword} {location}".strip()
                )

    unique_queries = []
    seen = set()

    for query in queries:
        normalized = normalize_query(query)
        key = normalized.casefold()

        if key not in seen:
            seen.add(key)
            unique_queries.append(normalized)

    return unique_queries


def save_keywords(queries, filename="generated_keywords.txt"):
    output = Path(filename)

    output.write_text(
        "\n".join(queries) + "\n",
        encoding="utf-8"
    )

    print(f"Saved {len(queries)} unique queries to {output}")


if __name__ == "__main__":
    country = input("Enter country: ").strip()
    industry = input("Enter industry: ").strip()

    custom_input = input(
        "Enter optional custom keywords separated by commas: "
    ).strip()

    custom_keywords = (
        [item.strip() for item in custom_input.split(",")]
        if custom_input else []
    )

    try:
        queries = generate_keywords(
            country,
            industry,
            custom_keywords
        )

        print(f"\nGenerated {len(queries)} unique queries:\n")

        for number, query in enumerate(queries, start=1):
            print(f"{number}. {query}")

        save_keywords(queries)

    except ValueError as error:
        print(f"ERROR: {error}")
