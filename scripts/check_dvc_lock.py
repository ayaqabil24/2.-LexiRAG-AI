"""Vérifie la cohérence du pipeline DVC sans le corpus ni les modèles."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def main():
    pipeline = yaml.safe_load((ROOT / "dvc.yaml").read_text(encoding="utf-8"))["stages"]
    locked = yaml.safe_load((ROOT / "dvc.lock").read_text(encoding="utf-8"))
    if locked["schema"] != "2.0" or pipeline.keys() != locked["stages"].keys():
        raise SystemExit("Le graphe déclaré et le verrou DVC divergent.")
    for name, stage in pipeline.items():
        record = locked["stages"][name]
        if stage["cmd"] != record["cmd"]:
            raise SystemExit(f"Commande DVC modifiée pour {name}.")
        for kind in ("deps", "outs"):
            entries = record.get(kind, [])
            if set(stage.get(kind, [])) != {entry["path"] for entry in entries}:
                raise SystemExit(f"Chemins DVC divergents pour {name}/{kind}.")
            for entry in entries:
                if not entry.get("md5"):
                    raise SystemExit(f"Empreinte DVC manquante pour {entry['path']}.")
    print(f"Verrou cohérent pour {len(pipeline)} étapes DVC.")


if __name__ == "__main__":
    main()
