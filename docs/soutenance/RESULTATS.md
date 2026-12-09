# Synthèse technique et résultats consolidés

LexiRAG AI répond à des questions sur des textes réglementaires marocains, avec des extraits et des citations vérifiables. Il recherche un passage par similarité cosinus dans ChromaDB, le soumet au générateur Qwen3 par LangChain et vérifie la preuve avant restitution. Les citations conservent le nom du document, la loi, l’article, les pages et les URL officielles.

## Corpus et traçabilité

- **14 PDF** issus du SGG, d’Adala, de la CNDP et de reproductions institutionnelles du Bulletin officiel. **1 268 pages**, dont **1 139 pages de texte exploitable**, **124 candidates à l’OCR** et **5 à revoir pour l’encodage**. Six pages supplémentaires ont reçu un avertissement d’encodage dans le rapport. Voir les catégories et numéros de pages dans l’[inventaire](inventaire-pdf.csv).
- **4 255 passages** indexés sur **10 PDF**, avec un embedding de 1 024 dimensions. L’empreinte du corpus, le verrou DVC et les digests Ollama assurent la comparaison avec la version évaluée. [Manifestes et métadonnées](../../data/metadata.csv)
- **16 essais MLflow** de recherche d’hyperparamètres et deux versions du registre. Le champion v2 a un seuil de 0,48 et K = 1. L’exercice de rollback de l’étape 10 a chargé la v2 puis la v1 sur un alias temporaire tout en préservant le champion. [Expérimentations](../../evaluation/rag_stage5_summary.json)

## Évaluation bilingue de l’étape 7

- **30 questions**, 15 paires FR/AR, dont 24 requêtes couvertes et six hors corpus. Les tests séparés de développement et d’injection ne sont pas inclus dans ces scores.
- **Recall@1 24/24** sur les cas couverts et **MRR@1 1,00**. Exactitude automatique **27/30** au total, **21/24** sur les cas couverts. **42/42 citations** ont passé les vérifications de provenance. La validité d’une citation ne certifie pas la fidélité de l’ensemble de la réponse.
- **6/30 refus** au total. Les six demandes hors corpus ont été refusées et aucun des 24 cas couverts de ce protocole ne l’a été.
- **15/15** en français et **12/15** en arabe avec la grille automatique. Deux réponses arabes dépendantes de sources françaises ont présenté des défauts de traduction. La politique du déploiement exige une citation dans la langue demandée. [Rapport et protocole évalués](../../evaluation/stage7/REPORT.md)

## Latences et exploitation

- Étape 7, pipeline RAG et jeu annoté · **18,96 s** en moyenne, **19,07 s** en médiane et **40,47 s** au P95. Cette mesure exclut le chargement initial et le transport HTTP.
- Étape 9, interface conteneurisée · **45,14 s** en français, **39,10 s** en arabe et **4,59 s** pour un refus. Il s’agit de cas ponctuels.
- Étape 10, six mesures HTTP avant et six après sur les mêmes cas · médiane **33,26 s** puis **36,69 s**. Aucun gain global démontré. La sonde de disponibilité a répondu en **62 ms** pendant une génération. Les délais de chargement à froid de Qwen3 et BGE-M3 restent importants.
- L’alerte réelle FastAPI de l’étape 10 s’est déclenchée en **48,14 s** et s’est résolue en **18,05 s** après le redémarrage. L’analyse de dérive a aussi utilisé des données synthétiques identifiées, séparées du trafic réel. [Rapport de supervision](../../evaluation/stage10/REPORT.md)
- Audit final · **50 tests réussis en 92,98 s**. La compilation du rapport et l’archive sont des livrables de préparation à la soutenance. [Audit](AUDIT.md)
