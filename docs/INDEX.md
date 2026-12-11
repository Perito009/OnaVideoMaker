# 📚 Documentation - OnaVideoMaker

Bienvenue dans la documentation complète d'OnaVideoMaker! 🎬

## 📖 Guides Principaux

### Pour Utilisateurs
- **[README.md](../README.md)** — Guide de démarrage principal
- **[GUIDE_CAMERA_PREVIEW.md](../GUIDE_CAMERA_PREVIEW.md)** — Prévisualisation caméra en détail
- **[Dépannage](./TROUBLESHOOTING.md)** — Solutions aux problèmes courants

### Pour Développeurs
- **[CONTRIBUTING.md](../CONTRIBUTING.md)** — Guide de contribution
- **[Architecture](./ARCHITECTURE.md)** — Conception du système
- **[API Reference](./API.md)** — Référence API
- **[Development Setup](./DEVELOPMENT.md)** — Configuration développement

### Historique
- **[CHANGELOG.md](../CHANGELOG.md)** — Historique complet des versions

---

## 🚀 Démarrage Rapide

1. **Installez les dépendances**
   ```bash
   pip install -r requirements.txt
   ```

2. **Configurez vos clés API**
   ```bash
   cp .env.example .env
   # Éditez .env avec vos clés
   ```

3. **Lancez l'application**
   ```bash
   python desktop_app.py
   ```

Voir [README.md](../README.md) pour plus de détails.

---

## 🎯 Cas d'Usage Courants

### Créer un clip Twitch court
1. Téléchargez votre VOD
2. Sélectionnez OpenAI/Claude comme LLM
3. Lancez l'analyse
4. Téléchargez le clip 9:16

### Générer des mèmes
1. Ajoutez vos mèmes dans `assets/memes/`
2. Donnez-leur des noms explicites (ou un `descriptions.json`)
3. L'Agent 2 les place automatiquement, en alternant les fichiers d'un clip à l'autre

### Ajuster la caméra
1. Modifiez largeur/hauteur/X/Y
2. Cliquez "👁 Prévisualiser la caméra"
3. Visualisez en temps réel

---

## 📁 Structure Docs

```
docs/
├── ARCHITECTURE.md          # Conception système
├── API.md                   # Référence API
├── DEVELOPMENT.md           # Setup développement
├── TROUBLESHOOTING.md       # Dépannage
├── BEST_PRACTICES.md        # Bonnes pratiques
└── EXAMPLES.md              # Exemples d'utilisation
```

---

## 🤝 Besoin d'Aide?

| Besoin | Ressource |
|--------|-----------|
| 🐛 Bug | [Issues](https://github.com/Perito009/OnaVideoMaker/issues) |
| 💡 Question | [Discussions](https://github.com/Perito009/OnaVideoMaker/discussions) |
| 🚀 Contribuer | [Contributing](../CONTRIBUTING.md) |
| 💬 Chat | [Discord](https://discord.gg/...) |

---

<div align="center">

**Exploration rapide:**
[Utilisateur](#📖-guides-principaux-pour-utilisateurs) | [Développeur](#📖-guides-principaux-pour-développeurs) | [Contributing](../CONTRIBUTING.md)

</div>
