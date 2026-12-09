# Exploitation et maintenance de LexiRAG AI

## Déploiement local

Démarrer Docker Desktop en mode Linux et reprendre la clé de l’API du projet dans le terminal. Le dossier `work/monitoring` reste local et ignoré par Git. Sous Windows, les fichiers héritent des ACL du dossier. Ils doivent rester accessibles uniquement aux opérateurs et au moteur Docker. Employer un chemin de travail non partagé ou un coffre de secrets pour un serveur.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt
.\.venv\Scripts\python.exe scripts/prepare_monitoring.py
docker compose --profile monitoring config --quiet
docker compose build api
docker compose --profile monitoring up -d --wait --wait-timeout 300
docker compose --profile monitoring ps -a
```

L’interface est disponible sur [la boucle locale, port 8080](http://127.0.0.1:8080/), [Prometheus sur le port 9090](http://127.0.0.1:9090/) et [Grafana sur le port 3000](http://127.0.0.1:3000/d/lexirag-monitoring/lexirag-ai-monitoring). Pour la première connexion à Grafana, utiliser le compte `admin` et le mot de passe du fichier `work/monitoring/grafana-password`, à consulter localement. Le compte est persisté dans le volume Grafana. La régénération du fichier ne change pas le compte existant. La clé Prometheus doit être resynchronisée après rotation de la clé FastAPI. Ne pas journaliser ces valeurs.

Si le contexte direct échoue sur un fichier à la demande OneDrive, lancer `.\.venv\Scripts\python.exe scripts/build_local_image.py`. Le script matérialise sous `work/docker` une copie de la liste des fichiers utiles à Docker. Les PDF, poids, index et caches restent dans leurs emplacements et montages existants.

Prometheus conserve les séries au plus 15 jours et limite son stockage à environ 1 Go. Le tableau de bord est provisionné au démarrage. Les alertes sont visibles sur la page [Alerts](http://127.0.0.1:9090/alerts) et aucune notification n’est envoyée à une destination externe. Les compteurs restent en mémoire de l’API et redémarrent avec elle. Prometheus conserve les séries passées. Les CPU et RSS affichés sont ceux du processus API. Utiliser `docker stats` pour une mesure ponctuelle de tous les conteneurs.

## Seuils et mesures

- **Disponibilité** — 30 s en échec avant alerte. La collecte FastAPI utilise la clé côté serveur. Les sondes HTTP indépendantes vérifient API, Ollama, MLflow et interface. Le test FastAPI mesure l’accès à l’exporteur. La métrique `lexirag_service_up` complète les sondes avec l’état vu par l’API.
- **Latences** — P95 de prédiction supérieur à 90 s sur 15 minutes, avec au moins 20 requêtes et 2 minutes de confirmation. La référence annotée de l’étape 7 était de 40,47 s, indépendamment du transport HTTP et du chargement initial. L’étape 8 a mesuré jusqu’à 75,20 s pour un cas conteneurisé. L’histogramme estime les quantiles par interpolation.
- **Erreurs serveur** — plus de 5 % de 5xx sur `/predict` pendant 2 minutes, fenêtre de 15 minutes et minimum de 20 requêtes. Les refus documentaires réussis au niveau HTTP sont des 200 et sont mesurés séparément.
- **Refus** — seuil de 35 % sur une heure, contre 20 % sur la référence équilibrée. La différence de composition du trafic suffit à déplacer ce taux. Interpréter le dépassement avec les langues et les scores.
- **Similarité** — moyenne inférieure à 0,55 en français ou 0,52 en arabe, soit environ 0,08 en dessous de la référence de test (0,629 et 0,599). Au moins 20 scores dans la langue sur une heure et confirmation de 5 minutes. Les refus sans recherche n’ont aucun score. Les histogrammes stockent le cosinus + 1 pour conserver une somme monotone.
- **Langues** — écart de plus de 25 points par rapport à la part arabe de 50 % du test apparié, avec les mêmes fenêtres et effectifs. Ce signal renseigne la composition du trafic. Les requêtes par langue comptent les prédictions produites, afin d’utiliser aussi la langue effectivement détectée par l’API.
- **Corpus** — une nouvelle empreinte du corpus déclaré par le champion déclenche un examen sur 24 heures. Vérifier l’empreinte DVC et l’actualité juridique au moins tous les 90 jours. Une date de revue absente reste à vérifier. Une empreinte stable ne prouve pas que le droit est à jour.
- **Pertinence juridique** — une baisse de Recall@1 d’au moins 10 points sur au moins 20 cas couverts annotés déclenche une réévaluation. La similarité, la latence et les refus sont des indicateurs d’exploitation. La fidélité, la validité des références et les faux refus nécessitent les cas annotés et une revue.
- **Ressources disponibles** — RSS API supérieur à 1 Gio ou moyenne CPU supérieure à 1,5 cœur pendant 5 minutes. Ces seuils concernent l’API. Les ressources Ollama doivent être vérifiées sur le serveur avant de lui assigner un budget.

Les seuils opérationnels et leurs fenêtres se modifient dans `prometheus/rules.yml`. Maintenir le fichier `drift-policy.json` aligné pour les seuils partagés. Tester avec `promtool check rules rules.yml` et `promtool test rules rules.test.yml`, puis redémarrer uniquement Prometheus pour appliquer les règles. L’analyse hors ligne utilise `scripts/detect_rag_drift.py --current <json> --reviewed-on AAAA-MM-JJ`. Le JSON contient seulement les champs agrégables des prédictions. Le mode `--synthetic` crée des cas explicitement identifiés qui ne sont jamais injectés dans les séries de la pile.

## Réévaluation, publication interne et rollback

1. Après un signal persistant, relever la période, la version, l’empreinte du corpus et les volumes de requêtes par langue. Rejouer la référence gelée avec des annotations et contrôler les citations et refus. Identifier les nouveaux cas à annoter sans intégrer les questions d’utilisateurs aux métriques.
2. Pour une mise à jour du corpus, vérifier les textes officiels et consigner l’état des textes, la date et la source dans les métadonnées. Sauvegarder les versions précédentes. Dans un environnement de préparation isolé, reproduire DVC. Réutiliser les embeddings seulement si l’identité du passage et le digest BGE-M3 concordent. Recalculer les passages ajoutés ou modifiés. Vérifier aussi les suppressions et la cohérence du nouvel index.
3. Réoptimiser les paramètres sur le jeu de développement. Vérifier l’ancien jeu de test et les nouveaux cas annotés, en contrôlant le français, l’arabe, les citations et les refus. Enregistrer dans MLflow une version numérique avec le digest des modèles, l’empreinte du corpus, les paramètres et le résultat de la revue. Associer le nouvel index vérifié à cette version avant la promotion.
4. Promouvoir manuellement après approbation et déplacer l’ancien champion vers `previous`. Conserver les deux index si le corpus a changé. Confirmer la version servie, les citations et la disponibilité. Aucun seuil d’alerte ne promeut un modèle.
5. En cas de régression, suspendre le trafic, restaurer l’index associé si nécessaire, repointer `champion` vers la version stable approuvée et vérifier `/ready`, `/model/info` et les cas essentiels. Documenter la décision et garder la version écartée pour analyse. L’exercice local `scripts/exercise_registry_rollback.py` utilise deux alias réservés, rejoue un refus réel avec chaque version et nettoie ses alias.

## Déploiement distant préparé

- Prévoir un hôte Linux dédié, avec 8 vCPU, 16 Gio de RAM et 50 Gio SSD comme point de départ pour une petite charge CPU. Réviser ces estimations après une mesure de concurrence, de stockage et de pointes mémoire. Ollama, MLflow et ChromaDB représentent une part importante de la capacité.
- Mettre l’interface derrière un reverse proxy TLS, avec certificats renouvelés, authentification de l’organisation et accès par réseau privé. Adapter la liste d’hôtes autorisés du relais et valider la transmission de l’origine HTTPS. Laisser Ollama, MLflow, Prometheus, Grafana et l’API hors de l’accès public. Utiliser des identités administratives distinctes, des clés tournantes, un coffre et des limites de débit et de concurrence adaptées à l’inférence CPU. Fixer aussi une limite de taille de requête au proxy.
- Sauvegarder les données DVC, les manifestes et le registre MLflow avec ses artefacts, puis les configurations de Grafana et les séries si leur conservation est nécessaire. Arrêter les écritures ou utiliser un instantané cohérent pour les bases SQLite. Chiffrer les copies, restreindre leurs accès, contrôler les empreintes et tester la restauration sur une pile isolée. Conserver une copie des index nécessaires aux rollbacks.
- Définir la finalité, la minimisation, la rétention, les droits des personnes et la gestion d’incident. Garder les métriques sans contenu des échanges. Examiner les obligations de notification auprès de la CNDP et les conditions de transfert avant tout hébergement à l’étranger. La mise en service distante reste soumise à validation opérationnelle et juridique. [Principes CNDP](https://www.cndp.ma/conditions/) · [Procédures](https://www.cndp.ma/procedures-de-notification-process/)
