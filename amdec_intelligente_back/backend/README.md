# SEAMTECH AMDEC — Full Stack (React + FastAPI + PostgreSQL + Ollama)

## 🗂️ Architecture complète

```
seamtech-project/
│
├── seamtech-backend/               ← Backend Python (FastAPI)
│   ├── app/
│   │   ├── main.py                 ← Point d'entrée FastAPI + lifespan + seed KPIs
│   │   ├── core/
│   │   │   └── config.py           ← Settings depuis .env
│   │   ├── db/
│   │   │   └── database.py         ← SQLAlchemy async + get_db()
│   │   ├── models/
│   │   │   ├── nc.py               ← Table non_conformites (28 colonnes AMDEC)
│   │   │   ├── fichier.py          ← Table fichiers (upload + statut)
│   │   │   ├── kpi.py              ← Table kpis
│   │   │   └── rag_chunk.py        ← Table rag_chunks (ref ChromaDB)
│   │   ├── schemas/
│   │   │   └── schemas.py          ← Pydantic validation
│   │   ├── services/
│   │   │   ├── amdec_service.py    ← Calcul G, O, D, IPR, priorité
│   │   │   ├── file_parser.py      ← Extraction xlsx/csv/pdf + mapping colonnes
│   │   │   ├── nc_service.py       ← CRUD NC + stats dashboard
│   │   │   └── upload_service.py   ← Pipeline upload complet
│   │   ├── rag/
│   │   │   └── rag_service.py      ← ChromaDB + Ollama llama3 + SSE stream
│   │   └── api/
│   │       ├── nc_routes.py        ← /api/nc/*
│   │       ├── file_routes.py      ← /api/files/*
│   │       ├── chat_routes.py      ← /api/chat/* (SSE streaming)
│   │       └── kpi_routes.py       ← /api/kpis/*
│   ├── scripts/
│   │   ├── init_db.sql             ← Créer user + base PostgreSQL
│   │   └── seed_initial_ncs.py     ← Insérer les 12 NC initiales SEAMTECH
│   ├── uploads/                    ← Fichiers uploadés (créé auto)
│   ├── chroma_db/                  ← Vecteurs ChromaDB (créé auto)
│   ├── requirements.txt
│   └── .env.example                → copier en .env
│
└── amdec-seamtech/                 ← Frontend React
    ├── src/
    │   ├── App.jsx                 ← Routing + chargement données API
    │   ├── utils/api.js            ← Client FastAPI + SSE chatStream()
    │   ├── utils/amdec.js          ← Helpers badges + couleurs
    │   ├── components/
    │   │   ├── Header.jsx
    │   │   └── Sidebar.jsx
    │   ├── pages/
    │   │   ├── Dashboard.jsx       ← Stats depuis PostgreSQL
    │   │   ├── Import.jsx          ← Upload → pipeline backend
    │   │   ├── ManualEntry.jsx     ← Formulaire → /api/nc/manual
    │   │   ├── AmdecTable.jsx      ← Tableau + filtres + export CSV
    │   │   ├── KPIs.jsx            ← KPIs depuis PostgreSQL
    │   │   └── Chat.jsx            ← SSE streaming llama3 + RAG
    │   └── index.css
    ├── .env                        ← REACT_APP_API_URL=http://localhost:8000
    └── package.json
```

---

## 🚀 Installation étape par étape

### Prérequis
- Python 3.11+
- PostgreSQL 15+
- Node.js 18+
- [Ollama](https://ollama.com) installé

---

### ÉTAPE 1 — Ollama (modèles IA)

```bash
# Installer Ollama (Linux/Mac)
curl -fsSL https://ollama.com/install.sh | sh

# Télécharger les modèles nécessaires
ollama pull llama3             # Modèle principal (réponses + extraction NC)
ollama pull nomic-embed-text   # Modèle d'embedding pour le RAG

# Vérifier
ollama list
ollama serve   # Lancer si pas déjà actif (port 11434)
```

---

### ÉTAPE 2 — PostgreSQL

```bash
# Se connecter en tant que superuser
sudo -u postgres psql

# Exécuter le script d'init
\i /chemin/vers/seamtech-backend/scripts/init_db.sql

# Vérifier
\l        # Voir les bases — seamtech_amdec doit apparaître
\q        # Quitter
```

---

### ÉTAPE 3 — Backend Python

```bash
cd seamtech-backend

# Copier le fichier d'environnement
cp .env.example .env
# Éditer .env si nécessaire (mot de passe PostgreSQL, etc.)

# Créer l'environnement virtuel
python -m venv venv
source venv/bin/activate        # Linux/Mac
# ou : venv\Scripts\activate    # Windows

# Installer les dépendances
pip install -r requirements.txt

# Lancer le backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Au premier démarrage, le backend :
✅ Crée automatiquement toutes les tables PostgreSQL  
✅ Insère les 26 KPIs SEAMTECH réels  

```bash
# Optionnel : insérer les 12 NC initiales SEAMTECH
python scripts/seed_initial_ncs.py
```

**Accéder à la doc API :**  
→ http://localhost:8000/docs  (Swagger UI)  
→ http://localhost:8000/health  

---

### ÉTAPE 4 — Frontend React

```bash
cd amdec-seamtech

# Installer les dépendances
npm install

# Lancer
npm start
```

→ http://localhost:3000

---

## 🔄 Flux de données (Upload)

```
Fichier xlsx/csv/pdf
        ↓
   FastAPI /api/files/upload
        ↓
   Sauvegarde disque (./uploads/)
        ↓
   Extraction texte (pdfplumber / pandas)
        ↓
   Mapping colonnes intelligent (40+ alias AMDEC)
        ↓
   Gestion données manquantes (defaults + score confiance)
        ↓
   Calcul AMDEC : G × O × D = IPR
        ↓
   Génération effet via llama3 (si absent)
        ↓
   Sauvegarde NC → PostgreSQL (table non_conformites)
        ↓
   Chunking texte (800 chars, overlap 150)
        ↓
   Embedding chunks via nomic-embed-text (Ollama)
        ↓
   Indexation → ChromaDB (./chroma_db/)
        ↓
   React recharge le tableau AMDEC ✅
```

## 💬 Flux RAG (Chat SSE)

```
Question utilisateur (React)
        ↓
   POST /api/chat/stream
        ↓
   Embedding question → nomic-embed-text
        ↓
   Recherche sémantique ChromaDB (top 5 chunks)
        ↓
   Récupération contexte NC (PostgreSQL, 30 dernières)
        ↓
   Prompt = SYSTEM + contexte RAG + contexte NC + question
        ↓
   llama3 stream (Ollama /api/chat stream:true)
        ↓
   SSE tokens → React (affichage temps réel) ✅
```

## 📐 Modèle AMDEC — Colonnes extraites

| Champ | Description | Alias reconnus |
|-------|-------------|----------------|
| `nc` | Mode de défaillance | nc, anomalie, écart, défaillance, mode de défaillance |
| `processus` | Processus concerné | processus, process, activité, flux |
| `operation` | Étape du processus | opération, op, étape, phase, step |
| `service` | Service responsable | service, département, unité |
| `cause` | Cause de la défaillance | cause, causes, raison |
| `cause_racine` | Cause racine | cause racine, root cause, 5M |
| `effet` | Effet sur client | effet, impact, conséquence |
| `gravite` (G) | Score gravité (1-10) | gravité, g, sévérité, severity |
| `occurrence` (O) | Score fréquence (1-10) | occurrence, o, fréquence, f |
| `detection` (D) | Score détection (1-10) | détection, d, contrôle |
| `ipr` | IPR = G×O×D | ipr, criticité, risk priority, npri |
| `action_corrective` | Action corrective | action corrective, ac, correction |
| `action_preventive` | Action préventive | action préventive, ap, prévention |
| `responsable` | Pilote de l'action | responsable, resp., pilote, owner |
| `delai_action` | Échéance | délai, échéance, due date |

## 🛠️ Variables d'environnement (.env)

```env
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=seamtech_amdec
POSTGRES_USER=seamtech_user
POSTGRES_PASSWORD=seamtech_pass_2025
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3
OLLAMA_EMBED_MODEL=nomic-embed-text
CHROMA_PERSIST_DIR=./chroma_db
UPLOAD_DIR=./uploads
CORS_ORIGINS=http://localhost:3000
```
