"""Commandes locales du chatbot LexiRAG."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--index-dir", type=Path, default=ROOT / "artifacts/chroma/lexirag")
    commands = parser.add_subparsers(dest="command", required=True)
    index = commands.add_parser("index")
    index.add_argument("--pages", type=Path, default=ROOT / "data/processed/pages.jsonl")
    index.add_argument("--cache", type=Path, default=ROOT / "work/rag/bge-m3.sqlite")
    index.add_argument("--embedding-digest", required=True)
    ask = commands.add_parser("ask")
    ask.add_argument("question")
    ask.add_argument("--language", choices=("auto", "fr", "ar"), default="auto")
    ask.add_argument("--threshold", type=float, default=0.48)
    ask.add_argument("--top-k", type=int, default=4)
    ask.add_argument("--json", action="store_true", dest="json_output")
    args = parser.parse_args()
    try:
        if args.command == "index":
            from lexirag.vector_store.chroma_index import build_index
            build_index(args.pages, args.index_dir, args.cache, args.base_url, args.embedding_digest)
        else:
            from lexirag.rag.chatbot import run_cli
            run_cli(args)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Erreur LexiRAG : {error}\n")


if __name__ == "__main__":
    main()
