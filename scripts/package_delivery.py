"""Exporte et vérifie l'archive académique depuis un commit Git local."""
from hashlib import file_digest
from pathlib import Path, PurePosixPath
import subprocess
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "LexiRAG-AI/"
REQUIRED = {"README.md", "Dockerfile", "docker-compose.yml", "dvc.lock", "docs/rapport/rapport.tex",
            "docs/soutenance/conformite.csv", "docs/soutenance/inventaire-pdf.csv"}
PRIVATE_PARTS = {".git", ".venv", "work", "outputs", "secrets", "blobs", "__pycache__", ".pytest_cache"}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def forbidden(name):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or PRIVATE_PARTS.intersection(path.parts):
        return True
    if any(part.startswith(".env") and part != ".env.example" for part in path.parts):
        return True
    if path.suffix.lower() in {".db", ".sqlite", ".sqlite3", ".gguf", ".safetensors", ".pem", ".key", ".pfx"}:
        return True
    if path.parts[:2] in {("data", "raw"), ("data", "processed")}:
        return not (path.name == ".gitkeep" or path.suffix == ".dvc")
    return path.parts[:2] == (".dvc", "cache") or path.suffix.lower() == ".pdf" and path.parts[:2] != ("docs", "rapport")


def main():
    commit = git("rev-parse", "HEAD").decode("ascii").strip()
    tracked = set(git("ls-tree", "-r", "-z", "--name-only", commit).decode("utf-8").split("\0"))
    tracked.discard("")
    if excluded := sorted(name for name in tracked if forbidden(name)):
        raise SystemExit("Fichiers exclus détectés : " + ", ".join(excluded))
    if missing := sorted(REQUIRED - tracked):
        raise SystemExit("Livrables absents du commit : " + ", ".join(missing))
    folder = ROOT / "outputs/livraison"
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / f"LexiRAG-AI-projet-40-{commit[:7]}.zip"
    subprocess.run(["git", "archive", "--format=zip", f"--prefix={PREFIX}",
                    f"--output={archive}", commit], cwd=ROOT, check=True)
    with ZipFile(archive) as package:
        files = {item.filename for item in package.infolist() if not item.is_dir()}
        if files != {PREFIX + name for name in tracked} or package.testzip() is not None:
            raise SystemExit("Intégrité ou contenu inattendu dans le ZIP.")
        if package.comment != commit.encode("ascii"):
            raise SystemExit("Le commentaire ZIP ne correspond pas au commit attendu.")
    with archive.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    print(f"{archive}\n{len(files)} fichiers, {archive.stat().st_size} octets\nSHA-256 {digest}")


if __name__ == "__main__":
    main()
