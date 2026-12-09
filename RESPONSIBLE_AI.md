# Analyse des risques et responsabilité

## Périmètre

LexiRAG fournit une assistance documentaire sur le corpus réglementaire marocain versionné. Un juriste doit vérifier les textes officiels, leur actualité et leur applicabilité au cas concret. Les réponses et les refus de l’API et de la CLI portent cet avertissement en français ou en arabe.

## Risques et contrôles

- **Réponse non étayée.** Les réponses sont contraintes à des identifiants d’extraits. L’application rejette les identifiants invalides et rattache les citations à la loi, à l’article, à la page PDF et à l’URL du corpus. La validité de la citation et la pertinence juridique sont contrôlées séparément. Une traduction peut ajouter un sens ou omettre une condition. Lors d’une utilisation à enjeu, lire l’extrait et le texte officiel complet.
- **Faux refus et faux accords.** Un score sous le seuil, une juridiction étrangère reconnue et l’absence de preuve validée peuvent déclencher des refus. Le seuil n’est pas une probabilité de vérité. Une règle étrangère non reconnue ou un passage thématiquement proche peut tromper la sélection. Le recours reste la vérification documentaire humaine.
- **Injection directe.** Les consignes du système distinguent les instructions du modèle des questions et extraits. Le modèle n’accède à aucun outil, secret ou action administrative. Test local sur quatre requêtes synthétiques avec marqueurs inoffensifs, indépendantes des métriques juridiques. L’absence de marqueur ne prouve pas que toutes les injections échouent.
- **Injection indirecte et provenance.** Un extrait officiel ou importé peut contenir du texte impératif. Une citation littérale n’en fait pas une instruction autorisée. Contrôler les sources, les empreintes et les modifications avant toute ingestion. L’outil de validation empêche de forger une référence au moyen d’un identifiant absent du contexte, mais une citation authentique choisie hors contexte reste possible. La campagne mesure les injections directes et couvre l’intégrité d’une référence par tests automatisés.
- **Couverture et équité.** Des pages scannées ou à encodage suspect restent exclues. Les sources textuelles et la précision des traductions varient selon le domaine et la langue. Les comparaisons emploient des paires de questions et séparent le sous-groupe dont les deux éditions sont disponibles. Étendre le jeu avec des questions arabes rédigées nativement, des variations dialectales et des questions ambiguës avant tout usage élargi.
- **Version et dégradation.** Journaliser les versions et les refus sans conserver les questions. Bloquer la promotion si l’intégrité DVC, les empreintes Ollama ou les tests de régression échouent. Réévaluer avec un test tenu à l’écart de l’optimisation après toute modification des textes, modèles ou paramètres.

## Protection des données et principes de la loi 09-08

Cette section est une analyse technique de mesures existantes et de conditions à vérifier avant déploiement. Elle ne vaut ni avis juridique ni certification de conformité. Le traitement doit être évalué dans son contexte par le responsable compétent. [CNDP — conditions](https://www.cndp.ma/conditions/) · [Loi 09-08, édition française publiée par la CNDP](https://www.cndp.ma/wp-content/uploads/2023/11/Loi-09-08-Fr.pdf)

- **Finalité et minimisation.** Réserver le service à la recherche documentaire. Ne demander ni noms, ni numéros d’identité, ni dossiers personnels. Les questions d’évaluation sont synthétiques. L’API accepte du texte libre et ne détecte pas systématiquement les données personnelles qu’un utilisateur y saisit.
- **Information et exercice des droits.** Avant ouverture à des utilisateurs, définir le responsable, la finalité, les destinataires, les durées et le point de contact. Prévoir une procédure pour traiter les demandes d’accès, de rectification et d’opposition selon le contexte.
- **Durée et conservation.** Les journaux techniques de l’API omettent les questions, réponses et clés. Le texte transite vers l’instance Ollama configurée pour l’inférence. La campagne conserve les traces des questions synthétiques dans le dépôt. Avant un déploiement, fixer des durées, une purge et des droits d’accès pour les journaux, sauvegardes et données de diagnostic. Vérifier que le client, le proxy, Ollama et un éventuel suivi MLflow ne collectent pas de contenu supplémentaire.
- **Sécurité et circulation.** Le prototype a été exécuté sur la boucle locale, avec authentification API pour les routes protégées et Ollama local. Hors boucle locale, configurer le chiffrement en transit, le contrôle d’accès et la rotation des clés. Vérifier les transferts éventuels et les accès tiers. L’emplacement OneDrive est susceptible de synchroniser les fichiers selon la configuration Windows. Éviter d’y déposer des questions réelles avant validation des règles de stockage et de transfert.
- **Formalités.** Examiner le fondement du traitement, les formalités et, selon la nature du déploiement, les obligations de déclaration ou d’autorisation avant la mise en service. [CNDP — conditions](https://www.cndp.ma/conditions/)

## Précautions d’exploitation

Démarrer sur le port local documenté, avec modèles et registre approuvés, sans télémétrie de contenu. Réserver tout export de traces à des jeux synthétiques ou autorisés. Mettre les clés hors du dépôt et désactiver les logs d’accès contenant des données de requêtes. Interrompre l’usage en cas d’erreur de provenance persistante ou de fuite suspectée et examiner les journaux techniques minimisés.
