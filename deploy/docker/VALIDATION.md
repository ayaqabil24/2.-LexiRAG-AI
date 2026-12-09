# Validation Docker de LexiRAG AI

## Construction et état initial

Le moteur Linux de Docker Desktop 4.102.0 a répondu en version 29.10.1. Docker Compose 5.8.1 a validé la configuration. BuildKit a construit l’image `lexirag-api:local` utilisée par l’API, MLflow et l’amorçage. Le premier transfert de contexte affichait 64,46 kB. Le build de reprise a transféré 16,68 kB et réutilisé la couche des dépendances Python. Docker a récupéré l’image de service `ollama/ollama:0.40.21`. Le conteneur Ollama a chargé les poids BGE-M3 et Qwen3:1.7b depuis le volume amorcé avec les fichiers locaux, sans téléchargement de poids.

L’amorçage a réussi sur le Bureau OneDrive avec les trois dossiers sources montés en lecture seule. ChromaDB utilise un volume dédié contenant l’index existant de 4 255 passages. L’état DVC est à jour (`dvc status --json` renvoie `{}`). Le registre MLflow conteneurisé conserve l’alias `champion` et les artefacts du modèle. L’API et MLflow publient leurs ports sur la boucle locale. La clé de validation a été générée pour la session et ne figure pas dans le dépôt.

## Tests locaux et politique de la langue

Pytest a exécuté **44 tests avec succès en 129,19 s**, avec les tests d’intégration HTTP activés. Ce total comprend les 41 tests déjà validés et trois tests qui couvrent la conversion des chemins d’artefacts, la protection de l’état déjà amorcé et le refus d’une traduction sans source dans la langue demandée.

T11-ar mélangeait les langues et traduisait mal le centre de chèques postaux. T12-ar ajoutait une finalité comptable absente de la disposition citée. Le profil Docker limite les réponses aux citations dans la langue demandée et conserve l’avertissement juridique. Les traductions juridiques devraient être validées par un spécialiste bilingue avant toute diffusion publique. [Analyse des erreurs de l’étape 7](../../evaluation/stage7/REPORT.md)

## Validation de l’API conteneurisée

Les contrôles ont confirmé HTTP 200 pour `/health`, `/ready`, `/docs`, `/openapi.json`, `/model/info` et `/metrics`. Une requête protégée sans clé a reçu HTTP 401. Une question vide a reçu HTTP 422. L’API annonce le modèle MLflow `champion` en version 2.

- **Français, champ du Code de commerce** — réponse citant l’article 1, 75,20 s de bout en bout, dont 18,51 s de recherche et 56,63 s de génération.
- **Arabe, données personnelles** — réponse citant l’article 1 de la loi 09-08, 42,06 s, dont 5,28 s de recherche et 36,65 s de génération.
- **Hors corpus** — refus sous le seuil de pertinence en 3,97 s, sans génération.
- **Arabe, demande liée au Code de commerce français** — refus `evidence_not_verified` en 36,58 s. Le contrôle de preuve a rejeté cette réponse avant que la politique de langue ait à intervenir.
- **Français, après redémarrage** — même contrôle de citation réussi en 26,43 s.

Les durées proviennent de requêtes séquentielles sur le moteur Docker local avec inférence CPU. Le nombre de mesures permet de vérifier le fonctionnement et d’observer la variabilité liée au chargement des modèles. Il ne permet pas d’estimer un percentile fiable.

## Persistance et ressources

Le premier redémarrage simultané a dépassé la fenêtre de disponibilité du script. Les journaux ont confirmé que l’API a rechargé le modèle lorsque MLflow est redevenu accessible. Le second contrôle a arrêté l’API, redémarré MLflow et Ollama et redémarré l’API après leurs contrôles de santé. La pile a retrouvé sa disponibilité en 42,98 s. Les identifiants des conteneurs et modèles Ollama, l’alias `champion`, les trois montages persistants, le manifeste ChromaDB et le SHA-256 de la base SQLite étaient identiques avant et après. Le SHA-256 correspondait aussi à celui de la base source.

Docker a rapporté **1 932 455 200 octets** pour l’image partagée API/MLflow et **8 634 858 884 octets** pour l’image Ollama. Le relevé `docker stats --no-stream` pendant la requête arabe a donné **292,8 Mio et 0,15 % CPU** pour l’API, **1,915 Gio et 3,09 %** pour MLflow et **1 007 Mio et 118,10 %** pour Ollama. Après les requêtes, le relevé a donné **273,3 Mio et 0,23 %**, **1,907 Gio et 1,38 %**, puis **640,3 Mio et 0,00 %**, respectivement. Ces valeurs sont des mesures instantanées. Docker compte 100 % par cœur CPU.

[Mesures JSON et réponses complètes](../../evaluation/docker_stage8_results.json) · [Capture de la sortie Docker Compose](compose-ps.txt)
