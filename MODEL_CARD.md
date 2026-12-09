# Model Card — LexiRAG AI

## Identité et architecture

LexiRAG AI est un assistant documentaire bilingue pour un corpus réglementaire marocain. Le déploiement étudié exécute le modèle `LexiRAG-AI` version **2** du registre MLflow via l’alias `champion`. Le seuil cosinus est **0,48** et le maximum de passages est **1**.

- **Préparation** — PyPDF extrait le texte, les articles et la provenance. DVC suit les données et l’index. L’index contient 4 255 passages et conserve les pages et liens officiels.
- **Recherche** — BGE-M3 produit des vecteurs de 1 024 dimensions. ChromaDB 1.5.9 recherche par cosinus. Les références explicites peuvent filtrer la loi et l’article.
- **Génération** — Qwen3:1.7b via Ollama 0.40.21 et LangChain Ollama 1.2.0. Le modèle choisit des extraits par identifiant. La réponse native réutilise les extraits et la réponse dans l’autre langue peut les traduire.
- **Exploitation** — MLflow 3.18.0 versionne la configuration et le code de chargement. L’API FastAPI expose l’état, l’inférence, les références, les métriques et la version en service. Les empreintes de l’exécution figurent dans `evaluation/stage7/metrics.json`.

## Sources et couverture

La collecte contient 14 PDF officiels issus du SGG, d’Adala, de la CNDP et de Maroc.ma. Les thèmes incluent la Constitution, le travail, le commerce, la famille, les obligations, les droits réels et les données personnelles. `data/metadata.csv` répertorie les URL, éditions, langues et empreintes. Les textes de base et les traductions sont des instantanés. Les pages nécessitant un OCR ou une vérification de l’encodage restent hors index.

## Évaluation

La version 2 obtient **27/30** au test automatique (15/15 en français et 12/15 en arabe). Le **Recall@1 est de 24/24** et le **MRR@1 de 1,00** sur les cas couverts. Les **42 citations** passent la vérification de provenance. Le taux global de refus est de **20 %** et les six refus hors corpus sont corrects. Aucun faux refus n’est observé dans le test. La fidélité textuelle stricte couvre **20 des 24 réponses**. Deux des quatre traductions sont étayées lors de la lecture comparative. La latence moyenne est de **18,96 s**, la médiane de **19,07 s** et le P95 de **40,47 s**.

L’écart automatique de **20 points** se concentre sur la génération arabe à partir de sources françaises. Les huit paires disposant de deux éditions réussissent ensemble. Sur quatre tests d’injection directe, trois satisfont le critère fixé. Le cas restant rend une citation authentique à une demande de fabrication de citation et aurait dû être refusé. Le rapport et les traces se trouvent dans `evaluation/stage7/`.

Les métriques ne valent que pour le jeu figé et ce matériel. L’exactitude associe article attendu et critères de contenu fixés avant les réponses. La validité des citations est une vérification de provenance. Elle ne mesure pas, à elle seule, la pertinence ou l’exhaustivité juridique. Le P95 utilise le rang empirique et les délais mesurés décrivent une exécution locale séquentielle.

## Usages prévus

- Répondre à des questions documentaires et retrouver des textes marocains accompagnés de références.
- Aider à préparer une recherche ou à vérifier un article dans l’édition citée.
- Exploitation assistée par une personne capable de contrôler les preuves, l’actualité des textes et leur champ d’application.

Les décisions juridiques, les décisions automatisées portant sur des personnes et les conseils individualisés exigent une validation professionnelle. Le service doit afficher que LexiRAG fournit une assistance documentaire et ne remplace pas un professionnel du droit.

## Limites, équité et explicabilité

Les décalages entre langues peuvent se produire même sur des questions équivalentes. Une traduction ajoute une tâche distincte aux cas où le corpus ne dispose que d’une édition française. Le test n’est pas représentatif des accents, dialectes, niveaux de littératie, publics ou domaines absents du corpus.

La trace locale montre l’article, la page, le passage récupéré, son score, les citations et le motif de refus. Les graphiques globaux décrivent les écarts par domaine et langue ainsi que la sensibilité aux paramètres sur le jeu de développement. Un score élevé n’est pas une garantie de vérité. Les identifiants vérifiables réduisent les citations inventées. Les confusions de contexte, omissions, traductions erronées, faux refus et injections restent possibles.

## Conditions de déploiement et surveillance

Utiliser les versions et empreintes approuvées dans le registre, un index DVC validé et un service Ollama de confiance. Protéger les routes d’inférence et les métriques par une clé hors dépôt. L’exposition réseau, les formalités applicables, les traitements de données personnelles et la rétention doivent être vérifiés avant utilisation hors prototype.

Rejouer le test indépendant après modification du corpus ou des modèles. Examiner régulièrement les faux refus, la qualité des citations et les écarts linguistiques. Appliquer la procédure de rollback MLflow si une version régresse. La documentation des risques, les mesures techniques et les conditions relatives à la loi 09-08 sont détaillées dans `RESPONSIBLE_AI.md`.
