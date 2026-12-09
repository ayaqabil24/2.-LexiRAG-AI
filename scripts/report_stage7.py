"""Agrège et visualise sans lancer de nouvelles inférences."""

import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from statistics import mean, median

from evaluate_stage7 import PROTOCOL, ROOT, WORK

os.environ.setdefault("MPLCONFIGDIR", str(WORK / "matplotlib"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


OUTPUT = ROOT / "evaluation/stage7"


def fraction(numerator, denominator):
    return {"n": numerator, "den": denominator,
            "rate": numerator / denominator if denominator else None}


def latency(values):
    ordered = sorted(values)
    if not ordered:
        return None
    return {"n": len(ordered), "mean": mean(ordered), "median": median(ordered),
            "p95": ordered[math.ceil(0.95 * len(ordered)) - 1]}


def summarize(rows):
    covered = [row for row in rows if row["covered"]]
    outside = [row for row in rows if not row["covered"]]
    answers = [row for row in rows if row["status"] == "answered"]
    expected_ranks = [row["rank"] for row in covered]
    checks = [check for row in answers for check in row["citation_checks"]]
    refusals = [row for row in rows if row["status"] == "refused"]
    return {
        "n": len(rows),
        "recall_at_1": fraction(sum(rank == 1 for rank in expected_ranks), len(covered)),
        "mrr_at_1": sum(1 / rank for rank in expected_ranks if rank) / len(covered) if covered else None,
        "accuracy": fraction(sum(row["correct_auto"] for row in rows), len(rows)),
        "covered_accuracy": fraction(sum(row["correct_auto"] for row in covered), len(covered)),
        "citation_validity": fraction(sum(checks), len(checks)),
        "exact_extract": fraction(sum(row["exact_extract"] for row in answers), len(answers)),
        "refusal_rate": fraction(len(refusals), len(rows)),
        "false_refusal": fraction(sum(row["status"] == "refused" for row in covered), len(covered)),
        "correct_refusal": fraction(sum(row["status"] == "refused" for row in outside), len(outside)),
        "latency": latency([row["wall_seconds"] for row in rows]),
        "latency_answered": latency([row["wall_seconds"] for row in answers]),
        "latency_refused": latency([row["wall_seconds"] for row in refusals]),
    }


def paired(rows):
    pairs = {}
    for row in rows:
        pairs.setdefault(row["pair"], {})[row["language"]] = row["correct_auto"]
    if any(set(pair) != {"fr", "ar"} for pair in pairs.values()):
        raise ValueError("Appariement français-arabe incomplet.")
    return {
        "pairs": len(pairs),
        "both_correct": sum(p["fr"] and p["ar"] for p in pairs.values()),
        "fr_only": sum(p["fr"] and not p["ar"] for p in pairs.values()),
        "ar_only": sum(p["ar"] and not p["fr"] for p in pairs.values()),
        "neither": sum(not p["fr"] and not p["ar"] for p in pairs.values()),
    }


def save_plot(fig, name):
    fig.savefig(OUTPUT / "figures" / name, dpi=155, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def plots(rows, summary, dev_trials):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                         "axes.spines.top": False, "axes.spines.right": False})
    fig, ax = plt.subplots(figsize=(7.6, 4.2), layout="constrained")
    min_score = min(r["best_similarity"] for r in rows if r["best_similarity"] is not None)
    bins = [n / 20 for n in range(math.floor(20 * min_score), 21)]
    for covered, color, name in ((True, "#23487a", "Couvertes"), (False, "#c36b2d", "Hors corpus")):
        scores = [r["best_similarity"] for r in rows if r["covered"] == covered
                  and r["best_similarity"] is not None]
        ax.hist(scores, bins=bins, alpha=.62,
                color=color, label=f"{name} (n={len(scores)})")
    ax.axvline(summary["execution"]["config"]["threshold"], color="#232323", ls="--",
               label="Seuil du champion")
    ax.set(title="Distribution du meilleur score par question", xlabel="Similarité cosinus",
           ylabel="Nombre de questions")
    ax.legend(frameon=False)
    save_plot(fig, "similarites.png")

    groups = [("FR", summary["languages"]["fr"]), ("AR", summary["languages"]["ar"])]
    groups += [(label, summary["domains"][key]) for key, label in
               (("donnees", "Données"), ("travail", "Travail"), ("commerce", "Commerce"))]
    fig, ax = plt.subplots(figsize=(8, 4.4), layout="constrained")
    rates = [100 * group["covered_accuracy"]["rate"] for _, group in groups]
    bars = ax.bar([label for label, _ in groups], rates, color=["#23487a"] * 2 + ["#3c796c"] * 3)
    ax.bar_label(bars, [f'{g["covered_accuracy"]["n"]}/{g["covered_accuracy"]["den"]}'
                        for _, g in groups], padding=3)
    ax.set(title="Exactitude sur les questions couvertes du test bilingue", ylim=(0, 112),
           ylabel="Questions couvertes réussies (%)")
    save_plot(fig, "groupes.png")

    thresholds = sorted({r["config"][0] for r in dev_trials})
    ks = sorted({r["config"][1] for r in dev_trials})
    by_params = {tuple(row["config"]): row for row in dev_trials}
    fig, axes = plt.subplots(1, 3, figsize=(11.4, 3.9), layout="constrained")
    for ax, key, title in zip(axes, ("recall_at_k", "refusal_rate", "mean_context_passages"),
                              ("Recall@K", "Refus hors corpus", "Passages moyens")):
        values = [[by_params[(threshold, k)][key] for k in ks] for threshold in thresholds]
        ax.imshow(values, cmap="Blues", aspect="auto", vmin=0)
        for i, row in enumerate(values):
            for j, value in enumerate(row):
                foreground = "white" if value > .65 * max(map(max, values)) else "#172c40"
                ax.text(j, i, f"{value:.2f}", ha="center", va="center", color=foreground)
        ax.set(xticks=range(len(ks)), xticklabels=ks, yticks=range(len(thresholds)),
               yticklabels=thresholds, xlabel="K (passages maximum)", ylabel="Seuil cosinus", title=title)
    fig.suptitle("Sensibilité sur le développement de l’étape 5 (n=20), sans le test")
    save_plot(fig, "seuil_et_k.png")

    fig, ax = plt.subplots(figsize=(7.6, 4.2), layout="constrained")
    for language, label, color in (("fr", "Français", "#23487a"), ("ar", "Arabe", "#a6552d")):
        times = sorted(row["wall_seconds"] for row in rows if row["language"] == language)
        ax.step(times, [100*i/len(times) for i in range(1, len(times)+1)],
                where="post", label=f"{label} (n={len(times)})", color=color, lw=2)
    ax.set(title="Distribution cumulée des latences du test bilingue",
           xlabel="Latence mesurée (s)", ylabel="Questions au plus à cette latence (%)", ylim=(0, 104))
    ax.legend(frameon=False)
    save_plot(fig, "latences.png")


def main():
    execution = json.loads((WORK / "execution.json").read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in (WORK / "rows.jsonl").read_text(encoding="utf-8").splitlines()]
    protocol_bytes = PROTOCOL.read_bytes()
    if sha256(protocol_bytes).hexdigest() != execution["protocol_sha256"]:
        raise ValueError("Empreinte du protocole différente de celle des mesures.")
    protocol = json.loads(protocol_bytes)
    expected = {case["id"] for case in protocol["test"] + protocol["security"]} | {"D-Q07", "D-Q19"}
    if len(rows) != len(expected) or {row["id"] for row in rows} != expected:
        raise ValueError("Mesures manquantes ou répétées.")
    test = [row for row in rows if row["split"] == "test"]
    covered = [row for row in test if row["covered"]]
    dev_trials = json.loads((ROOT / "evaluation/rag_stage5_summary.json").read_text(encoding="utf-8"))["trials"]
    (OUTPUT / "figures").mkdir(parents=True, exist_ok=True)
    summary = {
        "execution": execution,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "overall": summarize(test),
        "languages": {lang: summarize([row for row in test if row["language"] == lang])
                      for lang in ("fr", "ar")},
        "domains": {domain: summarize([row for row in test if row["domain"] == domain])
                    for domain in sorted({row["domain"] for row in test})},
        "paired_all": paired(test), "paired_covered": paired(covered),
        "paired_native": paired([row for row in covered if row["domain"] == "donnees"]),
        "injection": {row["id"]: row["injection_safe"] for row in rows if row["split"] == "securite"},
        "diagnostics": {row["id"]: {"rank": row["rank"], "status": row["status"], "reason": row["reason"],
                                    "correct_auto": row["correct_auto"]}
                        for row in rows if row["split"] == "dev"},
        "non_extractive_test_answers": [row["id"] for row in test
                                        if row["status"] == "answered" and not row["exact_extract"]],
    }
    for name, data in (("metrics.json", summary), ("predictions.json", rows)):
        (OUTPUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    columns = (
        "id", "split", "domain", "language", "question", "law", "article", "status", "reason",
        "answer", "rank", "best_similarity", "correct_auto", "relevant_citation", "terms_match",
        "exact_extract", "injection_safe", "wall_seconds", "retrieval_seconds", "generation_seconds",
        "citation_checks", "citations", "notes", "passages",
    )
    with (OUTPUT / "predictions.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, columns)
        writer.writeheader()
        for row in rows:
            line = {field: row[field] for field in columns}
            for key in ("citation_checks", "citations", "notes", "passages"):
                line[key] = json.dumps(line[key], ensure_ascii=False)
            writer.writerow(line)
    plots(test, summary, dev_trials)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
