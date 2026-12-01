import urllib.request
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
BASE_URL = "https://raw.githubusercontent.com/CAHLR/pyBKT-examples/master/data"
DATASETS = ["as.csv", "ct.csv"]


def download(name: str) -> None:
    path = DATA_DIR / name
    if path.exists():
        print(f"{name}: already downloaded")
        return
    print(f"{name}: downloading...")
    # A partial file would look like a finished download on the next run.
    tmp_path = path.with_suffix(".part")
    urllib.request.urlretrieve(f"{BASE_URL}/{name}", tmp_path)
    tmp_path.rename(path)
    print(f"{name}: {path.stat().st_size / 1_000_000:.1f} MB")


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    for name in DATASETS:
        download(name)


if __name__ == "__main__":
    main()
