# Architectures de LexiRAG AI

## Architecture globale

```mermaid
flowchart LR
    S["SGG, Adala, CNDP et BO"] --> D["PDF avec provenance et SHA-256"]
    D --> P["PyPDF et pipeline DVC"]
    P --> I["ChromaDB : passages indexés"]
    I --> R["RAG bilingue"]
    U["Navigateur"] --> W["Relais web FastAPI"]
    W --> A["API FastAPI"]
    A --> R
    M["Registre MLflow : champion"] --> A
    A --> O["Prometheus et Grafana"]
```

## Recherche et génération

```mermaid
flowchart LR
    Q["Question FR ou AR"] --> J{"Juridiction dans le périmètre ?"}
    J -- non --> N["Refus explicite"]
    J -- oui --> E["Embedding BGE-M3"]
    E --> C["ChromaDB : similarité cosinus"]
    C --> T{"Score au-dessus du seuil ?"}
    T -- non --> N
    T -- oui --> L["LangChain et Qwen3 : sélection de preuves"]
    L --> V{"Extraits et langue vérifiables ?"}
    V -- non --> N
    V -- oui --> X["Réponse, citations, pages et liens"]
```

La configuration de référence charge la version 2 avec un seuil de 0,48 et K = 1. Le seuil contrôle la transmission des passages au générateur. Le score mesure une similarité vectorielle. La politique Docker refuse les réponses nécessitant une traduction juridique non vérifiée.

## Docker Compose

```mermaid
flowchart LR
    WIN["Windows, ports en boucle locale"] --> WEB["Web : 8080"]
    WIN --> API["FastAPI : 8000"]
    WIN --> ML["MLflow : 5000"]
    WIN --> PR["Prometheus : 9090"]
    WIN --> GR["Grafana : 3000"]
    WEB --> API
    API --> ML
    API --> OL["Ollama : réseau interne"]
    API --> CH["Volume ChromaDB, lecture seule"]
    SD["Amorçage depuis les fichiers locaux"] --> CH
    SD --> MV["Volume MLflow"]
    SD --> OM["Volume des modèles Ollama"]
    MV --> ML
    OM --> OL
    PR --> PV["Volume de séries"]
    GR --> GV["Volume Grafana"]
```

## Monitoring et exploitation

```mermaid
flowchart LR
    API["API et export authentifié"] --> PR["Prometheus"]
    BB["Blackbox Exporter : API, Ollama, MLflow, Web"] --> PR
    PR --> GF["Grafana : 11 panneaux"]
    PR --> AL["Règles et page Alerts"]
    AL --> R["Revue MLOps humaine"]
    REF["Jeu annoté de référence"] --> R
    R --> C["Candidat MLflow et travaux DVC"]
    C --> H["Approbation, promotion ou rollback"]
```

Les séries ne contiennent pas le texte des échanges. Les signaux observables en production guident la revue. Les références juridiques annotées permettent de mesurer la pertinence et les faux refus.
