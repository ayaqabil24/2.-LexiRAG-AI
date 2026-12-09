"""Installe les fichiers secrets de la pile locale dans work/ (ignoré par Git)."""
import os
from pathlib import Path
import re
import secrets

ROOT = Path(__file__).resolve().parents[1]


def main():
    key = os.environ.get("LEXIRAG_API_KEY", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", key):
        raise SystemExit("Définir LEXIRAG_API_KEY avec la clé utilisée par l'API avant l'amorçage.")
    folder = ROOT / "work" / "monitoring"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = folder / "api-key"
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as stream:
        stream.write(key)
    password = folder / "grafana-password"
    try:
        fd = os.open(password, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd, "w", encoding="ascii") as stream:
            stream.write(secrets.token_urlsafe(32))
    print("Secrets locaux prêts dans work/monitoring.")


if __name__ == "__main__":
    main()
