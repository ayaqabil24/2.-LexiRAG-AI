# Démonstration en 20 minutes

## 0–2 min · Enjeu et périmètre

Présenter la question de recherche et le projet n°40. Expliquer le corpus marocain, la valeur des citations et la responsabilité du refus. Montrer le diagramme global. Décrire le parcours d’une question en 30 secondes.

## 2–5 min · Interface et citation française

Ouvrir l’interface locale et envoyer « Selon le Code de commerce marocain, que régit cette loi ? ». Pendant la génération, expliquer l’embedding, le seuil et le rôle de Qwen3. Vérifier l’article 1 et la page 5 depuis les citations. Faire remarquer le score, la version et l’avertissement.

## 5–8 min · Arabe, RTL et hors corpus

Passer à l’arabe et envoyer « ما تعريف المعطيات ذات الطابع الشخصي وفق المادة الأولى من القانون 09-08؟ ». Présenter l’article 1 de la loi 09-08 et ses pages 2 et 3. Revenir au français et demander « Quelle est la distance entre Jupiter et Neptune ? ». Expliquer pourquoi un refus HTTP 200 est un résultat fonctionnel.

## 8–11 min · Corpus, DVC et architecture RAG

Montrer l’inventaire et le pipeline DVC. Expliquer les 14 PDF collectés, les éditions qui se recouvrent et les 10 PDF ayant fourni des passages indexés. Présenter les 124 pages candidates à l’OCR et les cinq pages à vérifier pour l’encodage comme limitations distinctes. Utiliser `dvc status --json` et `dvc dag`.

## 11–14 min · MLflow et évaluation

Présenter la grille des 16 essais de recherche et le registre `champion` v2 / `previous` v1. Expliquer la séparation des jeux. Montrer les graphiques et les résultats bilingues de l’étape 7. Insister sur les dénominateurs et sur les deux traductions défectueuses.

## 14–17 min · API, Compose et supervision

Ouvrir Swagger, puis Prometheus et Grafana. Montrer les cinq cibles de collecte et la distinction entre métriques d’exploitation et pertinence annotée. Présenter les preuves de déclenchement et de résolution de l’alerte FastAPI dans le rapport de l’étape 10. Laisser la pile stable pendant l’exposé.

## 17–20 min · Résultats, limites et questions

Résumer le déploiement local, la persistance, les 50 tests et le rollback. Expliquer ce que le test de performance permet de conclure. Présenter la stratégie distante comme documentée, puis laisser le temps pour une première question. Si une génération dépasse le créneau, montrer la capture correspondante en l’identifiant comme preuve enregistrée.

### Avant d’entrer en salle

- [ ] Vérifier Docker Desktop, le port web, Swagger, MLflow, Prometheus et Grafana.
- [ ] Vérifier DVC, le modèle `champion` v2 et les modèles locaux Ollama.
- [ ] Vérifier que les captures et les graphiques sont accessibles sans Internet.
- [ ] Ouvrir les liens et l’inventaire avant le chronomètre. Tester l’affichage RTL.
- [ ] Préparer une clé API et l’accès Grafana dans le terminal ou le coffre local. Éviter l’affichage de ces secrets au projecteur.
- [ ] Vérifier l’archive et son empreinte. Préparer une copie locale du dossier de présentation.
- [ ] Lire les limites et s’exercer à expliquer les métriques avec leurs dénominateurs.
