"""Vérifie les PDF et exporte l'inventaire de l'index sans le modifier."""
import csv
from hashlib import file_digest
import json
from pathlib import Path
import sqlite3

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
TITLES = {
    "code-commerce.pdf": ("Code de commerce", 1),
    "code-famille.pdf": ("Code de la famille", 1),
    "code-travail.pdf": ("Code du travail", 1),
    "constitution-2011-adala.pdf": ("La Constitution", 1),
    "constitution-2011-bo.pdf": ("Bulletin officiel, édition de traduction officielle — La Constitution. – Promulgation.", 1),
    "constitution-2011.pdf": ("La Constitution — Édition 2011", 1),
    "decret-2-09-165.pdf": ("Décret n° 2-09-165 du 25 joumada I 1430 (21 mai 2009) pris pour l’application de la loi n° 09-08 relative à la protection des personnes physiques à l’égard des traitements des données à caractère personnel.", 1),
    "droits-reels-ar.pdf": ("قانون رقم 39.08 يتعلق بمدونة الحقوق العينية", 1),
    "droits-reels.pdf": ("Code des droits réels", 1),
    "loi-09-08-ar.pdf": ("ظهير شريف رقم 1.09.15 صادر في 22 من صفر 1430 (18 فبراير 2009) بتنفيذ القانون رقم 09.08 المتعلق بحماية الأشخاص الذاتيين تجاه معالجة المعطيات ذات الطابع الشخصي", 1),
    "loi-09-08-fr.pdf": ("Dahir n° 1-09-15 du 22 safar 1430 (18 février 2009) portant promulgation de la loi n° 09-08 relative à la protection des personnes physiques à l’égard du traitement des données à caractère personnel", 1),
    "loi-31-08-ar.pdf": ("القانون رقم 31.08 القاضي بتحديد تدابير لحماية المستهلك، كما تم تغييره وتتميمه", 1),
    "loi-53-05.pdf": ("Échange électronique de données juridiques", 1),
    "obligations-contrats.pdf": ("Dahir formant Code des obligations et des contrats", 1),
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def audit():
    data = ROOT / "data"
    index = ROOT / "artifacts/chroma/lexirag"
    with (data / "metadata.csv").open(encoding="utf-8-sig", newline="") as reader:
        metadata = list(csv.DictReader(reader))
    quality = read_json(data / "processed/quality_report.json")
    details = {row["file"]: row for row in quality["documents_detail"]}
    connection = sqlite3.connect((index / "chroma.sqlite3").as_uri() + "?mode=ro", uri=True)
    try:
        indexed = dict(connection.execute(
            "SELECT string_value, COUNT(*) FROM embedding_metadata "
            "WHERE key = 'filename' GROUP BY string_value"
        ).fetchall())
    finally:
        connection.close()
    if set(TITLES) != set(details) or set(TITLES) != {row["file"] for row in metadata}:
        raise SystemExit("Inventaire, titres vérifiés et rapport d’extraction divergents.")
    manifest = read_json(index / "manifest.json")
    if not set(indexed) <= set(TITLES) or sum(indexed.values()) != manifest["passages"]:
        raise SystemExit("Les métadonnées par fichier ne correspondent pas au manifeste.")
    result = []
    for metadata_row in metadata:
        name = metadata_row["file"]
        pdf_path = data / "raw" / name
        with pdf_path.open("rb") as pdf:
            actual_hash = file_digest(pdf, "sha256").hexdigest()
            pdf.seek(0)
            page_count = len(PdfReader(pdf).pages)
        q = details[name]
        if (actual_hash != metadata_row["sha256"] or page_count != int(metadata_row["pdf_pages"])
                or page_count != q["pages"] or pdf_path.stat().st_size != int(metadata_row["bytes"])):
            raise SystemExit(f"Taille, nombre de pages ou SHA-256 divergent pour {name}.")
        title, title_page = TITLES[name]
        result.append({
            **metadata_row, "titre_imprime": title, "page_du_titre": title_page,
            "etat_extraction": ("sans texte exploitable" if not q["text_pages"] else
                                "partielle" if q["text_pages"] != page_count else "complète"),
            "pages_texte": q["text_pages"], "pages_ocr": q["ocr_candidate_pages"],
            "pages_encodage_a_verifier": q["encoding_review_pages"],
            "pages_avertissement_encodage": q["encoding_warning_pages"],
            "passages_indexes": indexed.get(name, 0),
        })
    return result


def main():
    rows = audit()
    out = ROOT / "docs/soutenance"
    (out / "inventaire-pdf.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")
    with (out / "inventaire-pdf.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: ",".join(map(str, value)) if isinstance(value, list) else value
                             for key, value in row.items()})
    print(f"{len(rows)} PDF, {sum(int(row['pdf_pages']) for row in rows)} pages, "
          f"{sum(row['passages_indexes'] for row in rows)} passages vérifiés.")


if __name__ == "__main__":
    main()
