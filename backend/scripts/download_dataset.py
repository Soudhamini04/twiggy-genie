"""Fetch the official archive; verify bytes; extract only known JSON inputs."""
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile
from io import BytesIO
from hashlib import sha256

URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"
SHA256 = "c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f"
DATA = Path(__file__).resolve().parents[2] / "data"


def main():
    with urlopen(URL, timeout=40) as response:
        content = response.read(2_000_001)
    if sha256(content).hexdigest() != SHA256:
        raise ValueError("Dataset checksum differs from inspected v1; inspect before importing")
    DATA.mkdir(exist_ok=True)
    with ZipFile(BytesIO(content)) as archive:
        for name in ("restaurants.json", "dishes.json", "intents.json"):
            (DATA / name).write_bytes(archive.read(f"twiggy_genie_v1/{name}"))
    print(f"Verified v1 JSON files in {DATA}")


if __name__ == "__main__":
    main()
