# LexiRAG AI

Projet académique nº 40 du module **Déploiement d’applications intelligentes**, année universitaire 2026–2027. Encadrant indiqué dans le cahier des charges : Dr. El Mehdi EL GRAOUI. La disponibilité du sujet reste à confirmer auprès de l’encadrant.

## Objectif

Interroger un corpus réglementaire marocain et fournir des réponses dont les affirmations sont vérifiables dans les sources citées. Chaque passage devra rester lié à son document, à sa version et, lorsque disponible, à son article ou à sa page. L’évaluation couvrira la pertinence des passages retrouvés, la fidélité des réponses, la validité des citations et les cas où le corpus ne permet pas de répondre.

## Architecture prévue

- `src/lexirag/ingestion/` — collecte, extraction et normalisation des documents et de leurs métadonnées.
- `src/lexirag/rag/` — découpage, recherche, génération et citations. LangChain orchestrera le flux et Ollama exécutera Qwen3.
- `src/lexirag/vector_store/` — accès à ChromaDB et persistance de l’index.
- `src/lexirag/api/` — interface HTTP FastAPI qui appelle le module RAG.
- `apps/streamlit/` — interface utilisateur qui appelle l’API.
- `mlops/dvc/` — conventions de versionnement du corpus avec DVC.
- `mlops/mlflow/` — configurations et protocoles d’expérimentation MLflow.
- `mlops/evidently/` — configurations et rapports de suivi avec Evidently AI.
- `evaluation/` — protocole et questions de référence.
- `tests/unit/` et `tests/integration/` — tests Pytest.
- `data/raw/`, `data/processed/` et `artifacts/chroma/` — corpus brut, corpus préparé et index local.
- `deploy/docker/` — futurs fichiers Docker.

## Installation sous Windows

Utiliser Python **3.11 x64**. L’environnement de référence a été préparé avec **3.11.15**. Depuis la racine du projet, dans PowerShell :

```powershell
py -0p
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe scripts/check_environment.py
```

Créer le venv dans un dossier neuf. Si un ancien `.venv` existe avec une autre version de Python, le déplacer avant de le recréer. Sur cette machine, Python 3.11.15 a été extrait par uv dans `work/python/` sans enregistrement dans le lanceur Windows. Pour réutiliser cette copie, appeler directement son `python.exe` avec `-m venv .venv` à la place de `py -3.11`.

Le fichier `requirements.txt` fixe les versions directes et transitives validées sous Windows x64 avec Python 3.11. Pandas est maintenu à la version 2.2.3 car Evidently 0.7.23 utilise une fonction interne retirée de pandas 3.1.2. Le script vérifie l’interpréteur, Git, les imports et versions des dépendances, leur cohérence, Docker, Compose et l’inventaire des modèles Ollama. Il renvoie le code 1 si un contrôle échoue.

### Accès à PyPI

Les téléchargements nécessitent un accès HTTPS à `pypi.org` et `files.pythonhosted.org`. Sur cette session, l’erreur initiale sur PyPDF correspondait à un échec de résolution DNS. Après autorisation du réseau, PyPI a renvoyé les versions disponibles. Pour vérifier l’index et la configuration pip :

```powershell
.\.venv\Scripts\python.exe -m pip config debug
.\.venv\Scripts\python.exe -m pip index versions pypdf
```

### Ollama

Lancer Ollama dans un terminal. Pour réutiliser le binaire portable et son dossier de modèles, renseigner leurs chemins dans les variables de session suivantes :

```powershell
$env:OLLAMA_EXE = 'C:\chemin\vers\runtime\ollama.exe'
$env:OLLAMA_MODELS = 'C:\chemin\vers\models'
$env:OLLAMA_HOST = '127.0.0.1:11434'
& $env:OLLAMA_EXE serve
```

Dans un second terminal, définir également `OLLAMA_EXE` pour le script si Ollama n’est pas dans le PATH. Le serveur portable a listé `qwen3:1.7b` et `embeddinggemma:300m` et `bge-m3:latest`. Si `bge-m3` manque, le télécharger avec `& $env:OLLAMA_EXE pull bge-m3`, puis relancer le contrôle.

### Docker Desktop

Ouvrir Docker Desktop dans la session Windows interactive et attendre le démarrage du moteur Linux. Exécuter `docker version` pour vérifier les sections Client et Server, puis `docker compose version`. Si l’accès est refusé dans ce terminal, relever la sortie de `docker desktop status` et de `wsl --list --verbose` pour distinguer un problème Windows ou Docker Desktop d’une restriction de la session Codex.

## Corpus réglementaire

L’inventaire `data/metadata.csv` indique le titre, la référence réglementaire, la langue, la date de publication lorsqu’elle est établie, l’édition, la source officielle, la date de collecte, la taille et le SHA-256. Une notice de licence est renseignée lorsqu’elle a été relevée. Les consolidations sont des éditions datées. Plusieurs PDF peuvent représenter des éditions ou des langues différentes du même texte.

Les originaux sont dans `data/raw/`. Git suit les pointeurs `*.pdf.dvc`, `dvc.yaml` et `dvc.lock`. Les PDF et les données préparées sont conservés dans le cache DVC local. Aucun stockage distant DVC n’est configuré.

### Reproduire la préparation

Avec le venv installé, depuis la racine sous PowerShell :

```powershell
$env:PATH = "$PWD\.venv\Scripts;$env:PATH"
$env:DVC_SITE_CACHE_DIR = "$PWD\work\dvc-site-cache"
$env:DVC_SYSTEM_CONFIG_DIR = "$PWD\work\dvc-system-config"
$env:DVC_GLOBAL_CONFIG_DIR = "$PWD\work\dvc-global-config"
$env:DVC_NO_ANALYTICS = '1'
dvc repro
dvc status
python -m pytest -q
```

Les variables DVC gardent les accès dans le projet quand les répertoires Windows partagés sont inaccessibles. Avec le cache DVC d’origine, `dvc checkout` restaure les fichiers. Dans un clone sans ce cache, lancer `python scripts/restore_corpus.py` avant `dvc repro`. Le script accepte des copies de la taille et du SHA-256 inscrits dans l’inventaire. Si la source a changé, récupérer la copie exacte depuis le cache original ou documenter une nouvelle collecte.

La préparation produit `data/processed/pages.jsonl` et `data/processed/quality_report.json`. Chaque page conserve sa position à partir de 1, le libellé interne du PDF, le texte extrait et son URL source avec fragment de page. Le libellé interne peut différer du numéro imprimé dans le Bulletin officiel. Les titres d’articles détectés restent dans l’ordre et la graphie de l’extraction. Les pages image à faible contenu textuel sont signalées pour OCR. Les anomalies d’encodage détectées sont consignées séparément. Ce contrôle ne remplace pas une vérification de l’ordre de lecture ou des caractères de chaque page.

La première collecte comprend 14 PDF pour 10 textes, soit 1 268 pages. Le rapport classe 1 139 pages comme textuelles, 124 comme candidates à un OCR et cinq comme nécessitant une vérification de l’encodage. Pour la Constitution, la version Adala fournit 57 pages textuelles et une couverture signalée pour OCR. Les copies SGG et Maroc.ma sont conservées pour la provenance.

La validation TLS a échoué pour les copies DGSSI des lois 31-08 et 43-20. La loi 31-08 a été récupérée en arabe auprès du SGG. L’URL Adala essayée pour la loi 43-20 a répondu HTTP 404. La loi 43-20 est absente du corpus.

### Vérifier bge-m3

Démarrer le serveur portable Ollama avec son dossier de modèles existant. Dans un second terminal :

```powershell
& $env:OLLAMA_EXE list
$body = @{model='bge-m3'; input=@('Le contrat de travail', 'La Constitution'); keep_alive=0} | ConvertTo-Json
$result = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/embed' -Method Post -ContentType 'application/json' -Body $body
$result.embeddings.Count
$result.embeddings[0].Count
```

Le test local a produit deux vecteurs distincts de 1 024 dimensions.


## Roadmap

1. **Socle** — structurer le dépôt, initialiser Git et Python, préparer les dépendances.
2. **Corpus** — collecter les documents, conserver leur provenance, les préparer et les versionner avec DVC.
3. **RAG** — construire l’index ChromaDB, relier récupération et génération locale avec Qwen3, restituer les références des passages utilisés.
4. **Expérimentation et évaluation** — réaliser 15 expérimentations MLflow et comparer les résultats sur 30 questions annotées.
5. **Application et observabilité** — développer FastAPI et Streamlit, puis suivre la qualité avec Evidently AI.
6. **Livraison** — tester avec Pytest, déployer avec Docker et préparer le rapport et la présentation.

Étape actuelle — collecte, préparation et versionnement du corpus.
