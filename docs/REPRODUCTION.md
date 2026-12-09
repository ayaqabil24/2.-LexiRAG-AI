# Ressources et reproduction

## Ressources requises hors archive

- **Python 3.11 x64**, Git et Docker Desktop en mode Linux. Versions locales observées : Python 3.11.15, Docker 29.10.1 et Compose 5.8.1.
- **14 PDF aux empreintes figées**. Restaurer depuis une copie autorisée du cache DVC ou les URL de `data/metadata.csv`. Les sources peuvent évoluer. Le script de restauration refuse les fichiers dont la taille ou le SHA-256 diffèrent.
- **Poids Ollama** `bge-m3:latest` et `qwen3:1.7b`. Préserver les blobs et manifestes, ou récupérer des modèles aux digests indiqués dans `docs/soutenance/audit-services.json`. Les tags seuls ne figent pas les versions.
- **MLflow** : la base `work/mlflow/tracking.db` et les artefacts correspondants sont requis pour retrouver les mêmes runs, versions et alias. Une réexécution indépendante crée ses propres identifiants.
- **Index et cache** : conserver `artifacts/chroma/lexirag/` ou le cache DVC original. `work/rag/bge-m3.sqlite` permet de réutiliser les embeddings lors d’une reconstruction. Les données préparées sont sous `data/processed/`.
- **Secrets locaux** : définir une clé FastAPI et générer la configuration de monitoring dans `work/monitoring/`. Conserver ces valeurs hors du ZIP.

## Restaurer le corpus ou reconstruire les ressources

Depuis un clone ou une archive extraite dans un dossier neuf, installer l’environnement du README. L’archive ne contient pas `.git`. Une extraction autonome destinée à DVC peut être utilisée dans un dépôt local initialisé avec `git init`.

```powershell
$env:PATH = "$PWD\.venv\Scripts;$env:PATH"
$env:DVC_SITE_CACHE_DIR = "$PWD\work\dvc-site-cache"
$env:DVC_NO_ANALYTICS = 'true'
python scripts/check_dvc_lock.py
```

**Avec l’état sauvegardé** : restaurer le cache DVC avant `dvc checkout`, restituer le registre et les poids compatibles, puis vérifier `dvc status --json` et `dvc repro --dry`. L’état restauré doit comprendre les trois sources de l’amorçage Docker : `work/mlflow`, `work/ollama/models` et `artifacts/chroma/lexirag`. Sur OneDrive, ces dossiers doivent être disponibles hors ligne avant le montage.

**Sans l’état sauvegardé** : prévoir un accès réseau aux sources officielles et aux dépendances. Replacer les 14 PDF aux empreintes attendues et configurer Ollama nativement sur le port 11434. Pour la pile Compose, exposer le magasin de modèles sous `work/ollama/models` comme décrit dans la configuration existante, sans modifier les blobs.

```powershell
python scripts/restore_corpus.py
dvc repro
python scripts/inventory_corpus.py
```

Les embeddings du corpus sont calculés uniquement si l’index et les vecteurs attendus ne sont pas disponibles. Un fichier source différent exige une nouvelle collecte versionnée et une réévaluation. Pour reconstruire le registre, utiliser une zone locale distincte après avoir démarré Ollama et créé l’index. Examiner les résultats avant toute promotion vers un registre partagé.

```powershell
python scripts/experiment_rag.py
python scripts/registry_rag.py publish
```

Le script historique `publish` désigne le champion de l’environnement local à partir de son contrôle comparatif. Éviter son exécution sur le registre de démonstration déjà prêt. Pour reproduire les mesures de l’étape 7, vérifier d’abord l’identité des modèles et du corpus, puis exécuter `python scripts/evaluate_stage7.py` et `python scripts/report_stage7.py`. Les historiques de latence dépendent de la machine et du chargement des modèles.

Sur Windows avec le binaire Ollama dans le PATH, placer d’abord les poids au bon emplacement ou récupérer les modèles nécessaires dans le magasin local de la pile. En contrôlant les digests, les commandes suivantes évitent d’avoir deux magasins distincts.

```powershell
New-Item -ItemType Directory -Force work/ollama/models | Out-Null
$env:OLLAMA_MODELS = (Resolve-Path work/ollama/models).Path
$env:OLLAMA_HOST = '127.0.0.1:11434'
ollama serve
```

Dans un second terminal, vérifier `ollama list` et `Invoke-RestMethod http://127.0.0.1:11434/api/tags`. Si le magasin est vide, `ollama pull bge-m3` et `ollama pull qwen3:1.7b` permettent de le peupler. Comparer ensuite les digests à l’audit avant de reproduire le pipeline.

## Démonstration et vérifications de livraison

Exécuter la procédure de démarrage du README. Pour la validation, inspecter Docker et les cibles Prometheus, puis exécuter les tests avec `LEXIRAG_RUN_LIVE_API=1` sur un port séparé de l’API Compose. Les tests HTTP locaux ont besoin de l’Ollama natif et du registre local, même si les contrôles conteneurisés ont déjà réussi. Sans ressources RAG, exécuter `python -m pytest -q tests/unit`.

Le ZIP de remise peut être généré depuis le commit final avec `.\.venv\Scripts\python.exe scripts/package_delivery.py`. Le script contrôle les exclusions, valide le contenu et l’intégrité du ZIP puis écrit son SHA-256 à côté. L’archive contient les sources versionnées, la spécification des données, les figures et les captures, sans historique Git, fichiers secrets, copies PDF du corpus ni état d’exécution. Le dépôt original et ses volumes sont nécessaires pour restituer exactement les traces et le modèle enregistrés.

[Déploiement local, maintenance et stratégie distante](../deploy/monitoring/OPERATIONS.md)
