"""Récupère les PDF aux URL officielles et vérifie les empreintes du corpus."""

from hashlib import file_digest, sha256
from pathlib import Path
import sys
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lexirag.ingestion.prepare_corpus import load_metadata


def restore(row: dict[str, str], directory: Path) -> str:
    target = directory / row["file"]
    expected_size = int(row["bytes"])
    expected_digest = row["sha256"]
    if target.exists():
        with target.open("rb") as source:
            digest = file_digest(source, "sha256").hexdigest()
        if target.stat().st_size == expected_size and digest == expected_digest:
            return "déjà vérifié"
        raise ValueError("un fichier différent existe déjà à cet emplacement")

    request = Request(row["official_url"], headers={"User-Agent": "LexiRAG academic corpus"})
    with urlopen(request, timeout=45) as response:
        data = response.read(expected_size + 1)
    if len(data) != expected_size or sha256(data).hexdigest() != expected_digest:
        raise ValueError("la source ne correspond plus à la copie versionnée")

    with target.open("xb") as destination:
        destination.write(data)
    return "téléchargé et vérifié"


def main() -> int:
    directory = ROOT / "data" / "raw"
    directory.mkdir(parents=True, exist_ok=True)
    failed = False
    for row in load_metadata(ROOT / "data" / "metadata.csv"):
        try:
            print(f"{row['file']} : {restore(row, directory)}")
        except (OSError, ValueError) as error:
            print(f"{row['file']} : {error}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
