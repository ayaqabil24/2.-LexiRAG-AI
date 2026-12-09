# Questions du jury

**Pourquoi un RAG pour le droit ?**

Les faits recherchés sont versionnés dans des textes réglementaires. Le RAG permet de retrouver le passage utilisé et de montrer l’article, la page et la source officielle. Les évolutions du corpus peuvent être suivies séparément du modèle génératif.

**Que signifie un score de 0,62 ?**

Il mesure la similarité entre la question et le passage dans l’espace d’embedding. Le seuil filtre le contexte. Une référence pertinente et un extrait vérifiable restent nécessaires pour justifier une réponse.

**Pourquoi K = 1 ?**

Le champion issu de la comparaison est enregistré avec ce paramètre. Un contexte limité réduit le nombre de passages à examiner. Cela peut manquer des questions nécessitant plusieurs articles. Étendre K demanderait une nouvelle évaluation annotée.

**Comment mesurez-vous la fiabilité des citations ?**

Le protocole contrôle l’origine, l’article, les pages, l’URL et l’extrait. L’étape 7 a validé 42 citations sur 42 dans son échantillon. L’exactitude automatique de la réponse, mesurée indépendamment, est de 27 sur 30.

**Pourquoi les résultats diffèrent-ils en arabe ?**

Le jeu comporte des éditions bilingues de la loi 09-08 et des cas où seul le français est disponible. Deux traductions juridiques ont été jugées défectueuses. Le profil Docker exige des citations dans la langue demandée et conserve le refus documentaire.

**Les 4 255 passages représentent-ils 4 255 articles distincts ?**

Il s’agit de passages indexés, avec leurs métadonnées. Un article peut produire plusieurs passages. Des textes peuvent exister en plusieurs éditions. Quatre PDF restent sans passage, car leurs pages ne sont pas exploitables par la chaîne retenue.

**Que faut-il restaurer pour reproduire exactement le champion ?**

Les copies PDF au SHA-256 attendu, le verrou DVC, l’index concerné, les modèles Ollama aux digests vérifiés et le registre MLflow historique avec ses artefacts. La reconstruction complète exige plus de temps et ne reproduit pas les identifiants MLflow d’origine.

**Est-ce que la surveillance détecte une mauvaise réponse juridique ?**

Elle détecte des signaux comme une hausse des refus ou une baisse des scores. Il faut des exemples annotés pour mesurer une baisse du Recall@1, la fidélité et les faux refus. Une alerte déclenche une revue humaine.

**Le projet a-t-il été publié ou déployé en ligne ?**

Docker Compose a été construit et testé en local. La stratégie distante est documentée. Les actions de CI ont été vérifiées localement et aucun workflow GitHub n’a été exécuté.

**Pourquoi la latence reste-t-elle élevée ?**

Le chargement à froid des modèles, la recherche et la génération CPU contribuent au délai. Le découplage de la sonde et la réutilisation des connexions améliorent le comportement sous génération. L’essai avant/après n’a démontré aucun gain global d’inférence.

**Comment revenez-vous à une version stable ?**

Un opérateur vérifie la compatibilité de l’ancien index et des modèles, réoriente l’alias voulu, puis rejoue les cas critiques. Le test a prouvé le basculement d’un alias d’exercice v2 vers v1 et le chargement des deux versions.

**Comment protégez-vous les questions et la clé API ?**

Le navigateur passe par un relais qui détient la clé. L’historique reste local au navigateur et peut être effacé. Les métriques ne transportent aucun texte d’échange. Un déploiement distant nécessite contrôle d’accès, chiffrement, rétention adaptée et examen des obligations CNDP.
