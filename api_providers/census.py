import os
import requests

API = "https://api.census.gov/data"


def get_business_statistics(year, dataset, variables, geography):
    """
    Retrieve U.S. Census statistics for a geography.

    Example inputs depend on the chosen Census dataset:
      year: "2022"
      dataset: "cbp"
      variables: ["NAME", "ESTAB", "EMP"]
      geography: "state:06"

    This returns aggregate statistics, not individual company records.
    """
    api_key = os.getenv("CENSUS_API_KEY", "").strip()

    if not api_key:
        raise RuntimeError("U.S. Census API key is not configured.")

    if not str(year).isdigit():
        raise ValueError("Year must contain digits only.")

    if not dataset or "/" in dataset or ".." in dataset:
        raise ValueError("Invalid Census dataset.")

    if not variables or not all(
        isinstance(item, str) and item.strip() for item in variables
    ):
        raise ValueError("Provide at least one Census variable.")

    if not isinstance(geography, str) or not geography.strip():
        raise ValueError("A Census geography is required.")

    response = requests.get(
        f"{API}/{year}/{dataset}",
        params={
            "get": ",".join(variables),
            "for": geography,
            "key": api_key,
        },
        timeout=30,
    )
    response.raise_for_status()

    return response.json()
