# Audit de livraison

## Périmètre et source

Audit du projet n°40 « Assistant de recherche sur un corpus réglementaire », à partir de l’énoncé local fourni dans la conversation, qui identifie l’année 2026–2027 et le module Déploiement d’applications intelligentes. La fiche indique que la disponibilité du sujet reste à confirmer auprès du professeur. L’audit compare les fonctions au travail demandé et relève à part les technologies proposées. Il ne fournit aucune estimation de note.

La matrice [exigences et preuves](conformite.csv) distingue six exigences vérifiées qui couvrent le RAG, DVC, les expérimentations, l’évaluation, l’API et l’interface, ainsi que l’explicabilité et le monitoring. Le déploiement local et les tests constituent une septième exigence satisfaite. La préparation des données et la remise académique sont classées partielles. L’OCR reste à faire et les documents de soutenance sont préparatoires.

## Contrôles exécutés le 9 décembre 2026

- **Git** — base `76aa99a` vérifiée, branche `main`, aucun dépôt distant configuré lors du contrôle initial. La livraison est exportée depuis un commit local.
- **DVC et données** — `dvc status --json` a renvoyé `{}`. La reproduction à blanc indique les deux étapes à jour. Les 14 empreintes SHA-256 et nombres de pages ont été revérifiés. Le décompte par PDF a été obtenu en ouvrant la base SQLite ChromaDB en lecture seule.
- **MLflow** — les 16 essais inscrits dans le récapitulatif de l’étape 5 sont retrouvés en état `FINISHED`. `champion` vaut 2 et `previous` vaut 1. Le modèle servi indique seuil 0,48 et K = 1.
- **Docker** — Docker Linux 29.10.1 et Compose v5.8.1. La configuration du profil monitoring est valide. Sept services sont sains et l’amorçage s’est terminé avec le code 0. [Sortie Compose](captures/docker-compose.txt)
- **API, interface et monitoring** — Swagger, relais Web, MLflow, Prometheus et Grafana répondent HTTP 200. FastAPI déclare API, MLflow, Ollama et Chroma opérationnels. Cinq cibles Prometheus remontent. Le dashboard Grafana provisionné a onze panneaux et aucune alerte n’était active lors du contrôle. [Contrôles JSON](audit-services.json)
- **Tests** — `LEXIRAG_RUN_LIVE_API=1` avec le port de test distinct 18000. Résultat du dernier passage, **50 réussis en 92,98 s**.
- **Secrets et données** — le ZIP est construit par Git à partir des fichiers de livraison. La procédure vérifie la liste des entrées et lance Gitleaks sur l’historique. Le fichier `.env.example` contient un champ de clé vide.

## Limites à présenter

- Les 124 pages candidates à l’OCR et les cinq pages à encodage à vérifier restent exclues de l’index. Les 14 PDF collectés représentent 10 PDF contributeurs à l’index.
- L’évaluation bilingue correspond au modèle et au protocole de l’étape 7. Les protections de traduction introduites ensuite dans le profil Docker n’ont pas fait l’objet d’un nouveau test complet sur ces 30 questions.
- Les durées d’inférence restent élevées sur CPU. L’optimisation de l’étape 10 n’a pas montré de gain global d’inférence. Le test de disponibilité, la comparaison des six requêtes et les mesures de chargement doivent être présentés séparément.
- Le déploiement distant est documenté sans exécution. Le workflow GitHub Actions a été vérifié localement sans exécution sur GitHub. Le dépôt et le corpus restent locaux.

La [synthèse des résultats](RESULTATS.md) détaille les dénominateurs et les comparaisons.

### Latence constatée pendant la préparation de la soutenance

Une requête arabe de démonstration a dépassé le délai du relais web. FastAPI a répondu HTTP 200 après **246,85 s** selon les journaux serveur, alors que le navigateur avait déjà affiché l’expiration du délai. Les preuves des essais bilingues antérieurs sont conservées avec leur date et leur protocole. Pour la démonstration, lancer cette requête tôt et passer à la preuve enregistrée si nécessaire.

La relance a abouti dans le navigateur en **171,13 s** côté API, avec l’article 1 de la loi 09-08 et les liens CNDP vers les pages 2 et 3. La durée reste élevée. [Capture de la réponse arabe lors de l’audit](captures/reponse-ar-audit.jpg)
