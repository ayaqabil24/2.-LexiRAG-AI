"""Vérifie les prérequis et dépendances de LexiRAG AI sans les modifier."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.request import ProxyHandler, build_opener


DEPENDENCIES = {
    "langchain": "langchain",
    "langchain-text-splitters": "langchain_text_splitters",
    "langchain-ollama": "langchain_ollama",
    "langchain-chroma": "langchain_chroma",
    "chromadb": "chromadb",
    "pypdf": "pypdf",
    "mlflow": "mlflow",
    "dvc": "dvc",
    "fastapi": "fastapi",
    "uvicorn": "uvicorn",
    "streamlit": "streamlit",
    "evidently": "evidently",
    "pytest": "pytest",
    "python-dotenv": "dotenv",
    "httpx": "httpx",
}


def command(label, args, timeout=15):
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, errors="replace", timeout=timeout
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"[ERREUR] {label} — {error}")
        return False

    ok = result.returncode == 0
    print(f"[{'OK' if ok else 'ERREUR'}] {label}")
    for output in (result.stdout, result.stderr):
        if output.strip():
            print(output.strip())
    return ok


def check_ollama_models():
    opener = build_opener(ProxyHandler({}))
    try:
        with opener.open("http://127.0.0.1:11434/api/tags", timeout=5) as response:
            names = [model["name"] for model in json.load(response)["models"]]
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"[ERREUR] API Ollama et inventaire des modèles — {error}")
        return False

    print(f"[OK] API Ollama — modèles : {', '.join(names) or 'aucun'}")
    families = {name.rsplit("/", 1)[-1].split(":", 1)[0] for name in names}
    missing = {"qwen3", "bge-m3"} - families
    if missing:
        print(f"[ERREUR] Modèles absents — {', '.join(sorted(missing))}")
    return not missing


def main():
    expected_venv = Path(__file__).resolve().parents[1] / ".venv"
    python_ok = sys.version_info[:2] == (3, 11) and Path(sys.prefix).resolve() == expected_venv
    print(f"[{'OK' if python_ok else 'ERREUR'}] Python {sys.version.split()[0]} — {sys.executable}")

    checks = [
        python_ok,
        command("Git", ["git", "--version"]),
        command("Cohérence des dépendances", [sys.executable, "-m", "pip", "check"], timeout=60),
    ]
    for distribution, module in DEPENDENCIES.items():
        checks.append(command(
            distribution,
            [
                sys.executable, "-c",
                "from importlib import import_module; from importlib.metadata "
                "import version; import sys; import_module(sys.argv[2]); "
                "print(version(sys.argv[1]))",
                distribution, module,
            ],
            timeout=45,
        ))

    local_programs = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    program_files = Path(os.environ.get("ProgramFiles", Path.home()))
    ollama_candidates = (
        local_programs / "Programs" / "Ollama" / "ollama.exe",
        program_files / "Ollama" / "ollama.exe",
    )
    ollama = os.environ.get("OLLAMA_EXE") or shutil.which("ollama") or next(
        (str(path) for path in ollama_candidates if path.is_file()), "ollama"
    )
    checks.extend([
        command("CLI Docker", ["docker", "--version"]),
        command("Moteur Docker", ["docker", "version", "--format", "{{.Server.Version}}"]),
        command("Docker Compose", ["docker", "compose", "version"]),
        command("CLI Ollama", [ollama, "--version"]),
        check_ollama_models(),
    ])
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
