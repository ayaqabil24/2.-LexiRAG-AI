"""Construit l'image depuis un contexte matérialisé, compatible OneDrive."""
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ("Dockerfile", ".dockerignore", "requirements.txt", "requirements-api.txt",
         "deploy/docker/seed_state.py")
FOLDERS = ("src/lexirag", "apps/web")


def main():
    local = ROOT / "work" / "docker"
    local.mkdir(parents=True, exist_ok=True)
    context = Path(tempfile.mkdtemp(prefix="build-context-", dir=local))
    for filename in FILES:
        target = context / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / filename, target)
    for folder in FOLDERS:
        shutil.copytree(ROOT / folder, context / folder,
                        ignore=shutil.ignore_patterns("__pycache__", "*.py[cod]", ".env*", "secrets*"))
    print(f"Contexte de build : {context}", flush=True)
    subprocess.run(["docker", "build", "-t", "lexirag-api:local", str(context)], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
