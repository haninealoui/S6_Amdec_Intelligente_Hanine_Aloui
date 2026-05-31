# AMDEC Process — SEAMTECH (React App)

Application React complète pour la gestion AMDEC Process de SEAMTECH.

## 🗂️ Structure des fichiers

```
amdec-seamtech/
├── public/
│   └── index.html              # HTML racine
├── src/
│   ├── components/
│   │   ├── Header.jsx          # En-tête de l'application
│   │   └── Sidebar.jsx         # Navigation latérale
│   ├── data/
│   │   └── initialData.js      # Données initiales NC + KPIs SEAMTECH
│   ├── pages/
│   │   ├── Dashboard.jsx       # Vue d'ensemble & Top 10
│   │   ├── Import.jsx          # Import fichiers + analyse IA
│   │   ├── ManualEntry.jsx     # Saisie manuelle NC
│   │   ├── AmdecTable.jsx      # Tableau AMDEC complet
│   │   ├── KPIs.jsx            # Tableau KPIs & indicateurs
│   │   └── Chat.jsx            # Assistant IA conversationnel
│   ├── utils/
│   │   ├── amdec.js            # Logique calcul G, F, D, IPR + export CSV
│   │   └── api.js              # Appels API Anthropic + contexte SEAMTECH
│   ├── App.jsx                 # Composant racine + routing
│   ├── index.css               # Styles globaux
│   └── index.js                # Point d'entrée React
├── package.json
└── README.md
```

## 🚀 Installation & Démarrage

```bash
# 1. Installer les dépendances
npm install

# 2. Lancer en développement
npm start

# 3. Build pour production
npm run build
```

## ✨ Fonctionnalités

- **Dashboard** : Vue d'ensemble, KPIs clés, graphique par processus, Top 10 NC critiques
- **Import** : Glisser-déposer fichiers xlsx/csv/pdf, extraction IA des NC, calcul AMDEC auto
- **Saisie manuelle** : Formulaire NC avec analyse IA et calcul IPR instantané
- **Tableau AMDEC** : Registre complet filtrable, export CSV
- **KPIs** : Indicateurs SEAMTECH réels avec statuts OK/ALERTE/KO
- **Assistant IA** : Chat contextuel avec données NC + requêtes rapides

## 📐 Barèmes AMDEC

| Critère | Valeur |
|---|---|
| Gravité Mineure | 2 |
| Gravité Majeure | 5 |
| Gravité Grave | 7 |
| Gravité Catastrophique | 10 |
| Fréquence Ponctuelle | 4 |
| Fréquence Répétitive | 7 |
| Fréquence Très fréquente | 10 |
| Détection Clôturée | 2 |
| Détection Programmée | 5 |
| Détection En cours | 7 |

**IPR = G × F × D**
- \> 200 : CRITIQUE (action immédiate)
- 100–200 : ÉLEVÉ
- 50–100 : MOYEN
- < 50 : FAIBLE
