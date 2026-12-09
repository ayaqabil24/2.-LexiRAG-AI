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
$env:OLLAMA_EXE = '.\work\ollama\runtime\ollama.exe'
$env:OLLAMA_MODELS = (Resolve-Path '.\work\ollama\models').Path
$env:OLLAMA_HOST = '127.0.0.1:11434'
& $env:OLLAMA_EXE serve
```

Dans un second terminal, définir également `OLLAMA_EXE` pour le script si Ollama n’est pas dans le PATH. Le serveur portable a listé `qwen3:1.7b`, `embeddinggemma:300m` et `bge-m3:latest`. Si `bge-m3` manque, le télécharger avec `& $env:OLLAMA_EXE pull bge-m3`, puis relancer le contrôle.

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


## Chatbot RAG local

Le pipeline lit `data/processed/pages.jsonl`. Il découpe le texte aux intitulés d’articles, conserve les pages PDF d’origine pour chaque passage et ajoute un recouvrement aux fenêtres des articles longs. Les doublons exacts, après normalisation des espaces et de la casse, sont éliminés à loi, langue et numéro d’article identiques. Une rupture de pagination ou une page exclue réinitialise l’attribution de l’article. Les préambules et le texte sans numéro d’article attribuable ne sont pas indexés.

Les pages classées `ocr_candidate`, `encoding_review` ou `no_text` sont exclues. Cela limite notamment la couverture du décret 2-09-165 et de l’édition arabe du Code des droits réels. La Constitution est consultable via la version Adala. Les citations indiquent le numéro physique de page dans le PDF, qui peut différer de la pagination imprimée.

### Construire l’index

Avec les variables DVC et le venv de la section Corpus, garder Ollama ouvert et vérifier la présence de `bge-m3:latest` et `qwen3:1.7b`. La reconstruction vérifie l’empreinte du modèle d’embedding inscrite dans `dvc.yaml`.

```powershell
dvc repro index_articles
dvc status
```

L’index persistant se trouve dans `artifacts/chroma/lexirag/`. La première indexation sur CPU prend du temps. Le cache d’embeddings `work/rag/bge-m3.sqlite` réutilise les vecteurs des passages inchangés après interruption ou reconstruction. Le cache et l’index restent hors Git. Les requêtes ouvrent une copie de travail de l’index Chroma dans `work/rag/`, car Chroma modifie son fichier SQLite à l’ouverture. La sortie versionnée reste ainsi stable entre deux requêtes.

La copie Windows regroupe Python et le serveur Ollama portable sous `work/`. Depuis la racine du dossier, résoudre l’emplacement des modèles avec `Resolve-Path .\work\ollama\models` lorsque le serveur est lancé depuis un autre répertoire. La page 4 de la consolidation Adala du Code des obligations et des contrats imprime « cause liste ». Lorsque cet extrait est cité, le chatbot conserve ce libellé et signale la citation « cause licite » du Bulletin officiel n° 6950, avec son lien.

### Poser une question

```powershell
python scripts/lexirag.py ask "Que garantit l’article 24 de la Constitution du Maroc concernant la vie privée ?"
python scripts/lexirag.py ask "كيف تعرّف المادة الأولى من القانون المغربي 09-08 المعطيات ذات الطابع الشخصي؟" --language ar
python scripts/lexirag.py ask "Quel est l’âge minimum pour travailler ?" --threshold 0.48 --top-k 4 --json
```

`--language auto` sélectionne le français ou l’arabe d’après la question. Le seuil s’applique à la similarité cosinus entre la question et le passage. Lorsqu’une loi ou un article unique est reconnu dans la question, la recherche applique le filtre correspondant. Une question comparative conserve la recherche sur les références multiples. Sous le seuil, le chatbot répond par un refus sans appeler Qwen3. Un filtre refuse aussi les demandes qui désignent explicitement une juridiction étrangère reconnue. Si des passages sont retenus, Qwen3 sélectionne les identifiants des extraits pertinents. Le programme valide ces identifiants, restitue les extraits d’origine dans la langue demandée lorsqu’ils sont disponibles et génère une traduction lorsque les preuves sont dans l’autre langue. Les références sont ajoutées depuis l’index. Il reste nécessaire de vérifier la pertinence des extraits et, le cas échéant, la fidélité de leur traduction.

```powershell
python -m pytest -q
python scripts/evaluate_rag.py
```

Le jeu `evaluation/rag_smoke_questions.json` contient cinq questions juridiques et trois questions hors corpus. Les relevés `evaluation/rag_smoke_results.json` et `evaluation/rag_smoke_results.csv` consignent la langue, la réponse, les citations, les scores des passages retenus, le temps de recherche, le temps de génération et la validation de chaque cas. Le CSV utilise UTF-8 avec BOM. L’inventaire complet des fichiers locaux est dans `outputs/arborescence-complete.txt`. Le temps de réponse inclut l’embedding de la question et la génération éventuelle. Il exclut l’ouverture initiale de l’index.


La validation sur le Bureau a confirmé 4 255 passages, avec 2 145 embeddings réutilisés et 2 110 calculés. Les huit cas ont passé les contrôles, dont cinq réponses citées et trois refus. La latence totale médiane était de 21,01 s pour les réponses et de 2,04 s pour les refus. La recherche sans référence explicite a classé l’article 143 du Code du travail en première position, avec une similarité cosinus de 0,648. Pytest a exécuté 26 tests avec succès.

## Étape 5 — Expérimentations et registre MLflow

Le protocole local utilise 30 nouvelles questions annotées sur les documents versionnés, en français et en arabe. Les 20 questions de développement servent à la sélection automatique. Les 10 questions réservées servent à comparer le pipeline de référence au candidat sans réutiliser leurs résultats pour choisir les paramètres.

La grille balaie quatre seuils cosinus (`0.40`, `0.48`, `0.55`, `0.62`) et quatre tailles de contexte (`1`, `2`, `4`, `8`). ChromaDB calcule les huit premiers résultats une fois par question de développement. Le filtrage et le préfixe de ces résultats sont mesurés dans 16 runs distincts. Les critères sont le rappel de la référence attendue, le rang réciproque moyen, le taux de refus hors corpus et le nombre de passages transmis. Les deux runs de génération enregistrent citations, termes attendus, refus, résultats par cas et latence réelle. Les synonymes absents du jeu d’annotations peuvent nécessiter une lecture humaine. Les mesures portent sur ce corpus et ces questions.

Depuis la racine, avec le venv et Ollama démarrés :

```powershell
.\.venv\Scripts\python.exe scripts/experiment_rag.py
.\.venv\Scripts\python.exe scripts/registry_rag.py publish
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\mlflow.exe ui --backend-store-uri "sqlite:///$($PWD.Path.Replace('\','/'))/work/mlflow/tracking.db" --host 127.0.0.1 --port 5000
```

Ouvrir `http://127.0.0.1:5000` pour consulter les runs et le registre. La base SQLite et les artefacts restent dans `work/mlflow/`. Les résultats détaillés sont dans `work/mlflow/stage5_results.json` et le journal de promotion dans `work/mlflow/registry_audit.json`.

Le modèle `LexiRAG-AI` du registre contient le code d’inférence et la configuration versionnée. Le chargement vérifie les empreintes du corpus, de BGE-M3 et de Qwen3. L’index DVC et les modèles Ollama restent des dépendances locales. L’alias `champion` désigne la version retenue, `baseline` la configuration de l’étape 4 et `challenger` le candidat. L’alias `validation` sert à vérifier le passage au candidat puis le retour à la référence avant de choisir le champion. Une promotion exige des refus corrects, la conservation de chaque réussite du modèle de référence et une amélioration du résultat ou de la latence médiane sur le jeu de test.

```powershell
.\.venv\Scripts\python.exe scripts/registry_rag.py rollback
```

Cette commande échange `champion` et `previous` quand ils désignent deux versions distinctes. Le flux de publication teste le chargement du modèle après le retour arrière.

Le registre local désigne la version 2 comme champion et la version 1 comme version précédente. Le retour de 2 à 1 et le rétablissement de 2 ont été vérifiés. La référence a réussi 28 des 30 questions. Sur les dix questions réservées, les deux configurations ont réussi 10 sur 10. La médiane est passée de 11,91 s à 11,67 s lors de cette exécution. Sur les questions de développement, le nombre moyen de passages transmis est passé de 1,50 à 0,80 avec les mêmes scores de rappel et de rang. Le fichier `evaluation/rag_stage5_summary.json` associe ces mesures aux identifiants MLflow et au journal du registre.

## Étape 6 — API FastAPI locale

Depuis la racine du projet, avec le registre MLflow local et Ollama disponibles :

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt
$env:PYTHONPATH = (Resolve-Path .\src).Path
$env:LEXIRAG_API_KEY = (.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))").Trim()
.\.venv\Scripts\python.exe -m uvicorn lexirag.api.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Le profil API reprend les versions du fichier verrouillé `requirements.txt`. La clé doit contenir 32 à 256 caractères ASCII URL-safe. Utiliser l’en-tête `X-API-Key` pour les routes protégées. Les exemples utilisent l’interface de boucle locale.

- `GET /health` est public. Il signale l’état de l’API, du registre MLflow, d’Ollama et des fichiers Chroma. Il renvoie `degraded` si une dépendance manque.
- `GET /ready` et `GET /model/info` exigent la clé. Ils vérifient le chargement de la version désignée par `champion`. Une dépendance indisponible renvoie HTTP 503.
- `POST /predict` accepte `question` (1 à 1 000 caractères après suppression des espaces extérieurs) et `language` (`auto`, `fr`, `ar`). Un refus hors corpus est un résultat HTTP 200 avec `status: refused`. Une entrée invalide renvoie HTTP 422.
- `GET /metrics` expose des compteurs JSON locaux au processus et la latence moyenne et maximale des prédictions abouties.
- Swagger est disponible sur `http://127.0.0.1:8000/docs` et OpenAPI sur `http://127.0.0.1:8000/openapi.json`.

L’alias MLflow est résolu à chaque appel au pipeline. Le chargement utilise la version numérique correspondante pour que la prédiction et la version indiquée dans la réponse concordent. Un changement d’alias remplace la version en mémoire au prochain appel. Les journaux JSON contiennent un identifiant de requête, la route, le statut et la durée. Les questions, les réponses et les clés sont exclues des journaux de requêtes. L’API renvoie le même identifiant dans `X-Request-ID`.

Pour tester depuis le même PowerShell et réutiliser sa clé sans l’afficher, lancer Uvicorn en arrière-plan à la place de la commande au premier plan. Attendre que `GET /health` réponde avant d’envoyer la question.

```powershell
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$server = Start-Process -FilePath $python -ArgumentList '-m','uvicorn','lexirag.api.main:app','--host','127.0.0.1','--port','8000','--no-access-log' -WindowStyle Hidden -PassThru
$deadline = (Get-Date).AddSeconds(30)
do {
    try { $health = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 2 } catch { Start-Sleep -Milliseconds 500 }
} until ($health -or (Get-Date) -ge $deadline)
if (-not $health -or $health.status -ne 'ok') { throw 'API ou dépendance locale indisponible.' }
$headers = @{ 'X-API-Key' = $env:LEXIRAG_API_KEY }
$question = @{ question = 'Selon le Code de commerce marocain, que régit cette loi ?'; language = 'fr' }
$body = [Text.Encoding]::UTF8.GetBytes(($question | ConvertTo-Json -Compress))
Invoke-RestMethod 'http://127.0.0.1:8000/predict' -Method Post -Headers $headers -ContentType 'application/json; charset=utf-8' -Body $body
```

Variables facultatives : `LEXIRAG_MLFLOW_URI` pour la base locale de suivi et de registre, `LEXIRAG_OLLAMA_URL` pour Ollama et `LEXIRAG_ROOT` pour le dossier du corpus et de l’index. Par défaut, l’API utilise `work/mlflow/tracking.db` dans le projet et `http://127.0.0.1:11434` pour Ollama.

Libérer le port 8000 avant les tests HTTP, ou définir `LEXIRAG_API_TEST_PORT` sur un port libre. Depuis la racine :

```powershell
$env:LEXIRAG_RUN_LIVE_API = '1'
.\.venv\Scripts\python.exe -m pytest -q
```

Les tests ouvrent des serveurs Uvicorn locaux et écrivent le schéma OpenAPI, les mesures HTTP et les logs dans `work/api/`. La latence HTTP inclut le traitement de la requête et la réponse. Les champs `retrieval_seconds`, `generation_seconds`, `total_seconds` et `api_seconds` détaillent le temps côté serveur.

## Étape 7 — Évaluation, explicabilité et responsabilité

L’évaluation utilise la version désignée par `champion`, avec un test bilingue figé avant exécution. Les 30 questions du test comprennent 15 paires en français et en arabe, dont 12 couvertes. Quatre cas synthétiques d’injection et deux diagnostics de développement sont évalués à part.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_stage7.py
.\.venv\Scripts\python.exe scripts/report_stage7.py
.\.venv\Scripts\python.exe -m pytest -q
```

Le script d’inférence reprend les mesures de `work/stage7/` si le protocole et la configuration matchent. Le rapport, les sorties CSV et JSON et les graphiques PNG se trouvent dans `evaluation/stage7/`. La carte `MODEL_CARD.md` décrit le modèle et `RESPONSIBLE_AI.md` documente les risques et les mesures relatives aux données. L’API et la CLI affichent l’avertissement documentaire dans la langue de réponse.

## Étape 8 — Docker Desktop et Compose

Démarrer Docker Desktop avec le moteur Linux, puis exécuter ces commandes PowerShell depuis la racine du projet. La clé est conservée dans la session PowerShell. Pour réutiliser une clé, la charger depuis un gestionnaire de secrets ou un fichier `.env` local ignoré par Git, à partir du modèle `.env.example`.

```powershell
docker version
$env:LEXIRAG_API_KEY = (..venvScriptspython.exe -c 'import secrets; print(secrets.token_urlsafe(32))').Trim()
docker compose config --quiet
docker compose build api
docker compose up -d --wait --wait-timeout 260
docker compose ps
..venvScriptspython.exe deploy/docker/validate_stack.py
```

L’API écoute sur [127.0.0.1:8000](http://127.0.0.1:8000/health), sa documentation sur [Swagger](http://127.0.0.1:8000/docs) et MLflow sur [127.0.0.1:5000](http://127.0.0.1:5000). Les requêtes protégées utilisent l’en-tête `X-API-Key`. Les ports sont configurables via `LEXIRAG_API_PORT` et `LEXIRAG_MLFLOW_PORT`. Ollama reste accessible uniquement sur le réseau Compose.

Sur OneDrive, rendre les dossiers sources `artifacts/chroma/lexirag`, `work/mlflow` et `work/ollama/models` disponibles localement et terminer les écritures de l’index avant le premier démarrage. Compose lit ces trois montages en lecture seule pour amorcer des volumes Docker distincts. Il valide la compatibilité de l’index, des poids Ollama et de la configuration du modèle `champion`, puis adapte les chemins du registre aux conteneurs. Les changements ultérieurs du registre conteneurisé restent dans son volume. Les modèles et les embeddings du corpus sont réutilisés. Pour arrêter la pile et conserver l’état, utiliser `docker compose stop`. Le script de validation arrête l’API, redémarre MLflow et Ollama, puis attend leur disponibilité avant de remettre l’API en service. Ce redémarrage conserve les volumes. L’option `down -v` efface les volumes de cette pile.

L’étape 7 a relevé deux erreurs en arabe pour des sources françaises du Code de commerce. T11-ar mélangeait les langues et traduisait mal le centre de chèques postaux. T12-ar ajoutait un objectif comptable absent de la source. Le profil Docker `LEXIRAG_TRANSLATION_POLICY=source-only` refuse les réponses qui dépendent d’une citation dans une autre langue et maintient l’avertissement documentaire. Avant une diffusion publique, conserver ce réglage et faire vérifier les traductions juridiques par un spécialiste bilingue avant de les rendre disponibles. [Rapport de l’étape 7](evaluation/stage7/REPORT.md)


[Rapport de validation Docker](deploy/docker/VALIDATION.md)

## Étape 9 — Interface web et CI

L’interface est accessible sur [http://127.0.0.1:8080/](http://127.0.0.1:8080/). Elle utilise HTML, CSS et JavaScript, avec un relais FastAPI côté serveur. Le navigateur appelle uniquement le service web sur la même origine. Le relais transmet la clé à l’API par le réseau Docker interne au projet. La pile est prévue pour un usage local.

Depuis la racine et avec la même clé dans le terminal ou dans `.env`, construire l’image partagée puis démarrer le service web et ses dépendances.

```powershell
docker compose config --quiet
docker compose build api
docker compose up -d --wait --wait-timeout 260 web
```

Le service réutilise les volumes de l’étape 8 et conserve la politique de réponses fondées sur des sources dans la langue demandée. Le sélecteur de langue active le mode RTL pour l’arabe. Les références affichent les pages officielles, les extraits et les scores. Le navigateur conserve jusqu’à 30 échanges sur cet appareil. Le bouton d’effacement retire cet historique. Sur un appareil partagé, effacer l’historique après usage et éviter les données personnelles. En mode hors ligne, une page déjà ouverte permet de lire et d’effacer les échanges enregistrés. La génération nécessite les services locaux.

[Le workflow CI](.github/workflows/ci.yml) exécute les contrôles de syntaxe, les tests unitaires et de contrats HTTP, le scan Git, le contrôle du verrou DVC et le build Compose. Le lancement manuel vérifie aussi que l’image est importable dans un conteneur, sans publication. Sur une machine équipée d’Ollama et du corpus, la validation complète reste locale.

```powershell
$env:LEXIRAG_RUN_LIVE_API = '1'
$env:LEXIRAG_API_TEST_PORT = '18000'
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/check_dvc_lock.py
.\.venv\Scripts\python.exe -m dvc status --json
.\.venv\Scripts\python.exe -m dvc repro --dry
```

[Rapport de validation et captures](evaluation/stage9/REPORT.md)


## Étape 10 — Supervision et maintenance MLOps

Le profil Compose `monitoring` démarre Prometheus, Blackbox Exporter et Grafana. Préparer les secrets locaux avec `scripts/prepare_monitoring.py` en utilisant la même clé que FastAPI. Le tableau est accessible depuis [Grafana](http://127.0.0.1:3000/d/lexirag-monitoring/lexirag-ai-monitoring). Les métriques agrégées s’appuient sur la variante authentifiée `/metrics?format=prometheus`. Le contrat JSON de `/metrics` reste disponible.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt
.\.venv\Scripts\python.exe scripts/prepare_monitoring.py
docker compose build api
docker compose --profile monitoring up -d --wait --wait-timeout 300
```

[Procédures, seuils et stratégie de déploiement](deploy/monitoring/OPERATIONS.md) · [Rapport de validation](evaluation/stage10/REPORT.md)


## Roadmap

1. **Socle** — structurer le dépôt, initialiser Git et Python, préparer les dépendances.
2. **Corpus** — collecter les documents, conserver leur provenance, les préparer et les versionner avec DVC.
3. **RAG** — construire l’index ChromaDB, relier récupération et génération locale avec Qwen3, restituer les références des passages utilisés.
4. **Expérimentation et évaluation** — réaliser 15 expérimentations MLflow et comparer les résultats sur 30 questions annotées.
5. **Application et observabilité** — développer FastAPI et Streamlit, puis suivre la qualité avec Evidently AI.
6. **Livraison** — tester avec Pytest, déployer avec Docker et préparer le rapport et la présentation.

Étape actuelle — supervision et maintenance MLOps.
