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

Dans un second terminal, définir également `OLLAMA_EXE` pour le script si Ollama n’est pas dans le PATH. Le serveur portable a listé `qwen3:1.7b` et `embeddinggemma:300m`. Si `bge-m3` manque, le télécharger avec `& $env:OLLAMA_EXE pull bge-m3`, puis relancer le contrôle.

### Docker Desktop

Ouvrir Docker Desktop dans la session Windows interactive et attendre le démarrage du moteur Linux. Exécuter `docker version` pour vérifier les sections Client et Server, puis `docker compose version`. Si l’accès est refusé dans ce terminal, relever la sortie de `docker desktop status` et de `wsl --list --verbose` pour distinguer un problème Windows ou Docker Desktop d’une restriction de la session Codex.

## Roadmap

1. **Socle** — structurer le dépôt, initialiser Git et Python, préparer les dépendances.
2. **Corpus** — collecter les documents, conserver leur provenance, les préparer et les versionner avec DVC.
3. **RAG** — construire l’index ChromaDB, relier récupération et génération locale avec Qwen3, restituer les références des passages utilisés.
4. **Expérimentation et évaluation** — réaliser 15 expérimentations MLflow et comparer les résultats sur 30 questions annotées.
5. **Application et observabilité** — développer FastAPI et Streamlit, puis suivre la qualité avec Evidently AI.
6. **Livraison** — tester avec Pytest, déployer avec Docker et préparer le rapport et la présentation.

Le développement du pipeline et l’initialisation des services sont prévus après validation du socle.
