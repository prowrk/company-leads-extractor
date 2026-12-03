from datetime import datetime
from pathlib import Path


def timestamped_path(folder, filename, extension):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = f"{filename}_{timestamp}"
    extension = extension.lstrip(".")

    candidate = folder / f"{base}.{extension}"
    counter = 1

    while candidate.exists():
        candidate = folder / f"{base}_{counter}.{extension}"
        counter += 1

    return candidate


if __name__ == "__main__":
    print(
        timestamped_path(
            "exports",
            "companies",
            "csv",
        )
    )
