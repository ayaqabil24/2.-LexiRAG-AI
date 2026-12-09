# Dossier de rédaction scientifique LaTeX

Le fichier [rapport.tex](rapport.tex) est un manuscrit préparatoire en français. Il structure la problématique, le corpus, la méthode, la validation et la discussion. [references.tex](references.tex) contient les sources officielles et les rapports effectivement utilisés. L’identité des auteurs pourra être ajoutée avant remise.

[Aperçu PDF compilé](rapport-preparatoire.pdf) · quatre pages A4, vérifiées après rendu.

## Compilation

Utiliser une installation LaTeX avec pdfLaTeX, `graphicx` et `url`. Depuis ce dossier, exécuter deux fois `pdflatex -interaction=nonstopmode -halt-on-error rapport.tex` pour résoudre les renvois bibliographiques. Les figures se trouvent dans le sous-dossier `figures/`.

## Données qui étayent le manuscrit

- [Inventaire des PDF et provenance](../soutenance/inventaire-pdf.csv)
- [Diagrammes de conception](../soutenance/ARCHITECTURES.md)
- [Protocole gelé de l’étape 7](../../evaluation/rag_stage7_protocol.json) et [mesures](../../evaluation/stage7/metrics.json)
- [Résultats de supervision et latences mesurées](../../evaluation/stage10/results.json)
- [Synthèse de soutenance et dénominateurs](../soutenance/RESULTATS.md)

Les figures sont les exports d’évaluation de l’étape 7. La conclusion doit signaler le périmètre des tests, l’OCR exclu, la couverture linguistique, le déploiement distant non réalisé et les latences observées.
