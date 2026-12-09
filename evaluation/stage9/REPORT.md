# Étape 9 — Validation de l’interface et de la CI

## Parcours dans le navigateur

L’interface a été testée sur la pile Docker locale et interroge FastAPI par un relais serveur. Le navigateur n’envoie aucune clé API. La page et les scripts ne contiennent pas la clé. Le relais bloque les origines tierces et les noms d’hôte autres que la boucle locale et `localhost`.

- **Français** — l’article 1 du Code de commerce, page 5, est affiché avec son extrait et son lien Adala. Le score affiché est 0,621 et la durée API est de 45,14 s.
- **Arabe** — l’article 1 de la loi 09-08 est affiché avec les liens CNDP vers les pages 2 et 3. Le score affiché est 0,709 et la durée API est de 39,10 s.
- **Hors corpus** — la question sur la distance entre Jupiter et Neptune a produit un refus, avec un score de 0,337 et une durée API de 4,59 s.

Les trois cas ont affiché la version 2. Le chargement est visible pendant la génération et l’avertissement juridique accompagne l’interface et les réponses. Après rechargement, les trois échanges étaient disponibles dans l’historique local. L’affichage arabe a été vérifié sur une fenêtre de 390 × 844 px. Le document RTL mesure 375 px avec la barre de défilement et son contenu occupe la même largeur, sans débordement horizontal.

Les durées sont des mesures uniques affichées par l’API, sur cette machine. Elles incluent la recherche et la génération. Elles ne constituent pas un benchmark de charge.

[Capture du bureau en français](desktop-fr.jpg) · [Capture mobile en arabe](mobile-ar.jpg)

## Contrôles de CI/CD

**47 tests locaux réussis en 109,17 s**, dont les 44 tests existants. Les trois tests web supplémentaires couvrent la clé côté serveur, les contrôles d’hôte et d’origine, ainsi que les réponses d’erreur et de délai. Le build Docker, l’import de l’application dans l’image, la configuration Compose, Actionlint, la compilation Python, la syntaxe JavaScript et la vérification des dépendances ont été exécutés localement.

Gitleaks a identifié deux faux positifs sur des identifiants de conteneurs dans le rapport JSON historique de l’étape 8. Les exceptions sont limitées aux deux empreintes du commit d’origine. Le scan local avec ces exceptions n’a signalé aucun secret.

Le graphe DVC et les empreintes du verrou sont cohérents. `dvc status --json` a renvoyé `{}` et `dvc repro --dry` a confirmé que les deux étapes sont à jour. Aucun embedding du corpus n’a été recalculé.

Le workflow prêt pour GitHub Actions sépare les vérifications sans corpus ou Ollama de la suite d’intégration locale. Son lancement manuel vérifie que l’image est utilisable, sans registre ni déploiement. Les contrôles ont été reproduits localement. Aucun workflow n’a été exécuté sur GitHub et aucun code, image ou fichier du corpus n’a été publié.

[Workflow](../../.github/workflows/ci.yml)

## Interruption, retour du service et performances HTTP

Lors d’un arrêt ciblé de FastAPI, l’accueil a continué de répondre HTTP 200. Les routes de disponibilité et de prédiction du relais sont passées à HTTP 503. Le navigateur a signalé l’indisponibilité et l’échec de la requête tout en conservant les trois échanges. L’effacement de ces échanges a résisté au rechargement. Après remise en service, le relais a répondu HTTP 200 et le navigateur a de nouveau indiqué « Services disponibles ».

Les identifiants, noms et états des **12 conteneurs des autres projets** étaient identiques avant et après. Le relevé HTTP depuis Windows, après rétablissement, a mesuré 6,71 ms pour l’accueil, 5,40 ms pour la feuille de style, 4,02 ms pour le JavaScript et 41,94 ms pour le statut. Il s’agit de relevés ponctuels sur la boucle locale.

[Capture de l’interruption](api-interruption.jpg) · [Mesures et résultats JSON](results.json)

Un appel de disponibilité a ensuite attendu près de 30 s pendant une prédiction. Le relais et le navigateur disposent désormais de délais de 40 s et 45 s pour ce contrôle. Le navigateur évite les sondes simultanées. Après reconstruction du seul service web, trois nouvelles sondes ont répondu HTTP 200 en 118,11 ms, 49,13 ms et 71,25 ms. Les trois tests ciblés du relais sont repassés.
