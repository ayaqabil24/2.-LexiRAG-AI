# LexiRAG AI

Assistant de recherche documentaire sur le droit marocain. Projet académique nº 40 du module **Déploiement d’applications intelligentes**, année 2026–2027. L’énoncé fourni indique le Dr. El Mehdi EL GRAOUI comme encadrant.

LexiRAG AI répond en français et en arabe à partir d’extraits réglementaires, avec des liens vérifiables vers les pages officielles. Le système refuse lorsque les sources sont insuffisantes ou qu’une juridiction étrangère est reconnue. L’interface affiche un avertissement documentaire. Elle ne remplace pas un professionnel du droit.

[Audit et conformité](docs/soutenance/AUDIT.md) · [Dossier de soutenance](docs/soutenance/README.md) · [Dossier LaTeX](docs/rapport/README.md) · [Reproduction](docs/REPRODUCTION.md)

## Architecture et technologies

Les PDF officiels sont extraits avec PyPDF et suivis par DVC. Les passages sont rattachés à leur article et à leurs pages d’origine. BGE-M3 produit les embeddings, ChromaDB effectue la recherche et Qwen3 sélectionne les preuves via LangChain et Ollama. FastAPI charge l’alias `champion` du registre MLflow. Le relais web sert une interface HTML/CSS/JavaScript bilingue et conserve la clé API côté serveur. Docker Compose assemble la pile. Pytest, GitHub Actions, Prometheus et Grafana couvrent les contrôles et l’exploitation. [Diagrammes](docs/soutenance/ARCHITECTURES.md)

- `src/lexirag/` · ingestion, RAG, index, API et télémétrie.
- `apps/web/` · interface FR/AR et relais serveur.
- `data/` · métadonnées et pointeurs DVC. `artifacts/` · index local.
- `scripts/` et `mlops/mlflow/` · restauration, évaluation, recherche et registre.
- `deploy/` et `.github/workflows/` · déploiement, supervision et CI.
- `tests/`, `evaluation/` et `docs/` · validation, résultats et livraison académique.

## Corpus et versionnement DVC

Le dossier source regroupe **14 PDF**, **1 268 pages** et un index de **4 255 passages** issus de 10 PDF. Les textes et éditions sont référencés par leur SHA-256 et les URL officielles d’Adala, du SGG, de la CNDP et des autres reproductions institutionnelles. Les pages sont numérotées selon leur position dans le PDF, parfois différente de la pagination imprimée. [Métadonnées collectées](data/metadata.csv) · [Inventaire enrichi et vérifié](docs/soutenance/inventaire-pdf.csv)

Les pointeurs Git et le verrou DVC sont livrés. Le cache, les PDF, l’index, le registre vivant et les poids Ollama restent hors archive. DVC fonctionne sans distant configuré. La restauration des ressources et la reconstruction depuis les sources sont documentées séparément. [Ressources de reproduction](docs/REPRODUCTION.md)

## Installation et démarrage

Sur Windows, utiliser Python 3.11 x64 et Docker Desktop avec moteur Linux. Les commandes supposent que les ressources locales décrites dans le guide de reproduction sont présentes.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-api.txt
.\.venv\Scripts\python.exe -m pip check
$env:LEXIRAG_API_KEY = (.\.venv\Scripts\python.exe -c 'import secrets; print(secrets.token_urlsafe(32))').Trim()
.\.venv\Scripts\python.exe scripts/prepare_monitoring.py
docker compose --profile monitoring config --quiet
.\.venv\Scripts\python.exe scripts/build_local_image.py
docker compose --profile monitoring up -d --wait --wait-timeout 300
```

Sur une installation existante, réutiliser la clé configurée. La commande de build matérialise un contexte réduit sous `work/docker/` pour éviter les fichiers à la demande OneDrive. Le profil `monitoring` ajoute les services de supervision. Les commandes de la section [exploitation](deploy/monitoring/OPERATIONS.md) documentent également leurs secrets et ports.

## Utiliser LexiRAG

- [Interface web](http://127.0.0.1:8080/) · poser une question en français ou en arabe, ouvrir les sources et effacer l’historique local au besoin.
- [Swagger](http://127.0.0.1:8000/docs) · utiliser `X-API-Key` pour les routes protégées. `GET /health` expose l’état général. `GET /ready` vérifie le pipeline, `POST /predict` produit la réponse ou le refus et `GET /model/info` affiche la configuration servie.
- [MLflow](http://127.0.0.1:5000/) · consulter l’expérience LexiRAG-stage5 et le registre.
- [Prometheus](http://127.0.0.1:9090/targets) et [Grafana](http://127.0.0.1:3000/d/lexirag-monitoring/lexirag-ai-monitoring) · vérifier la collecte et suivre la disponibilité, les requêtes, les refus et les latences.

Pour tester le RAG sans interface, avec Ollama et l’index disponibles :

```powershell
.\.venv\Scripts\python.exe scripts/lexirag.py ask "Que régit le Code de commerce marocain ?" --language fr
```

## MLflow, évaluation et explicabilité

La recherche d’hyperparamètres couvre **16 essais** sur quatre seuils et quatre valeurs de K. La version **2** utilise un seuil cosinus de **0,48** et **K = 1**. Le protocole bilingue indépendant de l’étape 7 comprend 30 questions. Il a observé **27/30** réponses automatiquement jugées exactes, **24/24** pour Recall@1 sur les cas couverts, **42/42** citations valides dans l’échantillon et **6/6** refus attendus hors corpus. Les résultats se rapportent au protocole et à la configuration de l’étape 7. [Résultats, figures et méthode](evaluation/stage7/REPORT.md) · [Model Card](MODEL_CARD.md)

L’explicabilité s’appuie sur les passages, scores, extraits, pages, sources et raisons de refus. Les résultats ventilés par langue et domaine figurent dans le dossier d’évaluation. Les erreurs de traduction et leurs analyses sont conservées avec ces résultats.

## Sécurité, responsabilité et CI/CD

La clé API reste côté serveur et hors Git. Les métriques excluent le contenu des conversations. L’historique web réside dans le navigateur et peut être effacé. Dans Docker, une citation dans la langue demandée est requise avant restitution. Les droits et obligations liés aux données doivent être vérifiés avant une utilisation distante. [Responsabilité et risques](RESPONSIBLE_AI.md)

Le workflow vérifie les dépendances, les tests légers, le verrou DVC, les règles Prometheus, les secrets et le build. Ces contrôles ont été vérifiés localement et aucun run n’a eu lieu sur GitHub. Les intégrations nécessitant l’index, Ollama et MLflow restent locales. L’audit final a exécuté **50 tests avec succès**. [Workflow](.github/workflows/ci.yml) · [Audit final](docs/soutenance/AUDIT.md)

```powershell
$env:LEXIRAG_RUN_LIVE_API = '1'
$env:LEXIRAG_API_TEST_PORT = '18000'
.\.venv\Scripts\python.exe -m pytest -q
```

## Monitoring, maintenance et rollback

Prometheus collecte `/metrics?format=prometheus` avec une clé de collecte et surveille les cibles par Blackbox Exporter. Grafana provisionne onze panneaux avec des volumes persistants. Les alertes détectent indisponibilité, erreurs, hausse des refus, baisse de similarité, dérive linguistique, changement d’empreinte et ressources API. Un arrêt réel et un retour au nominal ont été testés. La pertinence juridique nécessite une réévaluation annotée. La promotion MLflow est manuelle après validation, avec une procédure de rollback éprouvée sur un alias de test. [Exploitation et procédures](deploy/monitoring/OPERATIONS.md)

## Limites et perspectives

Les 124 pages signalées pour OCR et les cinq pages à revoir pour l’encodage sont exclues. Les traductions juridiques générées présentent des risques établis sur le test bilingue. Les latences CPU restent élevées. L’étape 10 n’a pas démontré de baisse globale du temps d’inférence. Une revue du corpus, la validation humaine des traductions et une nouvelle évaluation annotée font partie des travaux possibles. Le déploiement distant reste documenté sans mise en service.


## Flux de traitement et vérification

```mermaid
flowchart LR
  PDF --> PyPDF --> BGE[BGE-M3] --> ChromaDB
  Interface --> FastAPI --> ChromaDB
  ChromaDB --> Qwen3 --> V{Preuves suffisantes}
  V -->|Oui| Citations
  V -->|Non| Refus
```

Pour contrôler une réponse, ouvrir la page officielle citée et comparer le passage à la question. Le [guide de reproduction](docs/REPRODUCTION.md) décrit les ressources à restaurer en plus du dépôt Git.
