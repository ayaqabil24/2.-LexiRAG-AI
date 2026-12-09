# Étape 10 — Validation locale du monitoring MLOps

## Pile, requêtes et protections observées

La pile Docker locale reprend le champion MLflow **v2** et l’index ChromaDB de **4 255 passages**. Les poids Ollama et les embeddings préexistants ont été réutilisés. DVC a renvoyé `{}`. Les 50 tests Pytest ont réussi en 117,21 s, dont les 47 tests précédemment validés.

Le contexte de build ouvert directement depuis OneDrive a échoué sur `requirements-api.txt`. La construction a abouti depuis une copie locale des seuls fichiers autorisés par `.dockerignore`, toujours dans le dépôt, sous `work/stage10`. Docker a vérifié l’installation Python avec `pip check`. Grafana était sain à l’intérieur du conteneur, mais le port était inaccessible avec le seul réseau interne. Son rattachement au réseau frontal a rétabli l’accès sur la boucle locale. Les volumes restent persistants.

Prometheus a collecté les métriques de l’API et les quatre sondes. Le navigateur a affiché la version, l’état des services, les séries de requêtes et de latence, la distribution de cosinus et les mesures de ressources. Le collecteur a accès à l’export par une clé lue depuis un fichier monté. L’export n’inclut aucun texte de question ou réponse, identifiant d’utilisateur, secret ou identifiant de requête.

Deux requêtes françaises sur le Code de commerce ont cité l’article 1. Les deux questions arabes sur les données personnelles ont cité l’article 1 de la loi 09-08. Les deux questions hors corpus ont été refusées sous le seuil. Les références et les scores observés sont identiques à ceux des contrôles avant optimisation pour les mêmes questions.

## Avant et après optimisation

Le protocole lance les mêmes trois demandes deux fois, dans le même ordre, par le relais HTTP et sur le même champion. La médiane globale passe de **33,26 s à 36,69 s** et la moyenne de **30,06 s à 31,68 s**. Les moyennes par cas passent de 33,26 s à 38,52 s en français, de 50,21 s à 51,66 s en arabe et de 6,71 s à 4,87 s pour le refus. L’effectif, l’état de chargement et la variance ne permettent pas de conclure à un gain global.

L’étape 7 avait mesuré 18,96 s de moyenne, 19,07 s de médiane et 40,47 s de P95 sur le jeu annoté, hors transport et chargement initial. Les étapes 8 et 9 mesuraient des appels différents selon le moment. Pour les trois parcours repris ici, l’étape 8 relevait 75,20 s, 42,06 s et 3,97 s. L’étape 9 affichait respectivement 45,14 s, 39,10 s et 4,59 s côté API. Ces chiffres historiques contextualisent les fenêtres et seuils. Ils ne sont pas fusionnés pour calculer une tendance.

Le relais réutilise désormais son client HTTP. La sonde d’un champion chargé vérifie ses dépendances sans attendre le verrou d’inférence. Le contrôle a répondu en **62 ms**, cinq secondes après le début d’une réponse française. Une sonde de l’étape 9 avait attendu environ 30 s pendant une prédiction. Les délais de l’interface restent de 220 s pour la génération et 45 s pour la disponibilité.

Le premier appel instrumenté a passé 27,79 s en recherche et 24,99 s en génération. Le deuxième appel français est descendu à 3,95 s et 20,15 s. Le premier relevé de recherche inclut l’appel BGE-M3 et ne sépare pas le temps de chargement propre au modèle. Le journal Ollama a comptabilisé **39, 89, 39 et 89 tokens**, avec un temps d’évaluation des tokens de **2,80 à 15,67 s** selon la réponse. Ces durées excluent la préparation du prompt et ne couvrent pas toute la génération. Le plafond Qwen3 de 240 tokens et le déchargement explicite après requête sont conservés. `ollama ps` ne listait aucun modèle après le benchmark. Un relevé Docker pendant l’inférence a mesuré **3,762 Gio et 90,59 % CPU** pour Ollama, contre **252,5 Mio et 1,43 % CPU** pour FastAPI. Une stratégie de maintien en mémoire nécessiterait un essai dédié sous contrainte RAM.

Un diagnostic Ollama distinct, hors parcours RAG, a mesuré le chargement d’après les durées de l’API Ollama. Qwen3 est passé de **22,03 s à 19,86 ms** de chargement et de **27,50 s à 2,71 s** au total pour un court appel à 12 tokens. BGE-M3 est passé de **12,04 s à 3,37 ms** de chargement et de **12,65 s à 0,54 s** au total pour l’embedding de la même question française. Un seul modèle a été gardé en mémoire à la fois pendant 90 s dans ce diagnostic. Les deux modèles ont ensuite été déchargés. Ce résultat confirme l’intérêt d’un essai dédié en mémoire avec un budget RAM connu. Le réglage du champion n’a pas changé.

## Contrôles de dérive

Promtool a validé la configuration et les neuf alertes. Les scénarios synthétiques de baisse de similarité, hausse des refus et panne Ollama ont réussi. L’analyse séparée sur 25 prédictions synthétiques signale une dérive de latence, de refus, de proportions linguistiques et du score arabe. La pertinence annotée reste indéterminée pour ces données. La fenêtre réelle de six requêtes ne permet pas de conclure à une dérive. Les résultats synthétiques ne sont pas entrés dans les métriques de l’API.

Le corpus est versionné et le détecteur demande une date de revue juridique. Aucun contrôle récent de l’ensemble des textes officiels n’a été attesté à cette étape. La date inconnue déclenche donc une demande de revue.

## Alerte, persistance et rollback

L’arrêt ciblé de FastAPI a fait passer `LexiRAGAPIDown` à l’état actif en **48,14 s**. Après le démarrage de l’API, Prometheus a confirmé le retour à l’état normal en **18,05 s**. Le redémarrage de Prometheus et de Grafana a conservé les séries interrogées au même instant historique et le même dashboard provisionné. Le SHA-256 de ChromaDB correspond au résultat de l’étape 8. Les sept services en fonctionnement ont retrouvé un état sain et le service d’amorçage s’est terminé avec le code 0.

Le test MLflow a chargé la version **2** depuis un alias temporaire, a redirigé cet alias vers la version stable **1**, puis a chargé cette dernière. Les deux versions ont refusé la question hors juridiction. Le champion de service est resté en version **2** et les deux alias temporaires ont été retirés. Les identifiants, noms et états des **12 conteneurs d’autres projets** étaient identiques avant et après.

Le déploiement est local. La stratégie distante couvre le proxy HTTPS, les accès, les limites de charge, les sauvegardes et les exigences de protection des données. Aucun serveur distant n’a été démarré et aucune donnée n’a été transférée vers un hébergement distant.

[Résultats techniques JSON](results.json) · [Mesures CSV](latencies.csv) · [État Compose](compose-ps.txt) · [Dérive synthétique](drift-synthetic.json) · [Fenêtre réelle](drift-observed.json)

[Capture Grafana, synthèse](grafana-overview.jpg) · [Capture Grafana, métriques](grafana-metrics.jpg)

Le contrôle final a détecté un faux signal « corpus modifié » dû à une série publiée avant le chargement des métadonnées. La règle compte désormais les empreintes non vides et distinctes. Promtool a confirmé l’absence d’alerte pour une initialisation sans empreinte et le déclenchement pour deux empreintes différentes. Après mise à jour, Prometheus a retrouvé une seule empreinte et aucune alerte active.
