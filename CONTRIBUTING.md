# 🤝 Guide de Contribution

Merci de votre intérêt pour contribuer à **OnaVideoMaker**! Ce guide vous aidera à comprendre nos normes et processus.

---

## 📋 Code de Conduite

Soyez respectueux, inclusif et constructif. Toutes les contributions sont appréciées, qu'elles soient petites ou grandes.

---

## 🐛 Signaler un Bug

### Avant de signaler
- Vérifiez que le bug n'a pas déjà été signalé dans [Issues](https://github.com/Perito009/OnaVideoMaker/issues)
- Testez avec la dernière version du code
- Consultez la [documentation](./GUIDE_CAMERA_PREVIEW.md)

### Comment signaler
1. Allez à [Issues](https://github.com/Perito009/OnaVideoMaker/issues)
2. Cliquez sur **New Issue**
3. Utilisez le titre format: `🐛 BUG: Description courte`
4. Remplissez le modèle avec:
   - Description du bug
   - Étapes pour reproduire
   - Résultat attendu vs actuel
   - Version Python, OS, et dépendances
   - Screenshots si applicable

---

## ✨ Proposer une Fonctionnalité

1. Ouvrez une **Issue** avec le titre: `✨ FEATURE: Description`
2. Décrivez:
   - Cas d'usage
   - Solution proposée
   - Alternatives considérées
   - Impact sur les utilisateurs actuels

Attendez le feedback avant de coder!

---

## 🔧 Configuration de Développement

### 1. Forkez et clonez
```bash
git clone https://github.com/YourUsername/OnaVideoMaker.git
cd OnaVideoMaker
git remote add upstream https://github.com/Perito009/OnaVideoMaker.git
```

### 2. Créez une branche de feature
```bash
git checkout -b feature/NomFonctionnalité
```

### 3. Installez en mode développement
```bash
python -m venv venv
source venv/bin/activate  # ou venv\Scripts\activate (Windows)
pip install -r requirements.txt
pip install pytest pytest-cov black flake8  # Outils dev
```

### 4. Lancez les tests
```bash
pytest tests/
pytest --cov=.  # Avec couverture
```

---

## 📝 Normes de Code

### Style Python
- Utilisez **Black** pour le formatage
  ```bash
  black desktop_app.py main.py
  ```
- Vérifiez avec **Flake8**
  ```bash
  flake8 desktop_app.py main.py
  ```
- PEP 8 partout sauf exceptions documentées

### Nommage
- Variables/fonctions: `snake_case`
- Classes: `PascalCase`
- Constantes: `UPPER_SNAKE_CASE`

### Commentaires et Docstrings
```python
def process_video(input_path: str, model: str = "default") -> dict:
    """
    Traite une vidéo avec le modèle IA spécifié.
    
    Args:
        input_path: Chemin vers le fichier vidéo
        model: Modèle IA à utiliser (default, fast, etc.)
    
    Returns:
        Dictionnaire avec résultats du traitement
    
    Raises:
        FileNotFoundError: Si le fichier n'existe pas
    """
    pass
```

---

## 🔄 Processus de Pull Request

### 1. Préparez votre branche
```bash
# Mettez à jour avec le upstream
git fetch upstream
git rebase upstream/main

# Lancez les tests
pytest tests/
black .
flake8 .
```

### 2. Committez avec messages clairs
```bash
# Format: type: description
# Types: feat, fix, docs, style, refactor, perf, test, chore

git commit -m "feat: ajouter prévisualisation caméra avec zoom"
git commit -m "fix: corriger bug détection mèmes"
git commit -m "docs: améliorer guide d'installation"
```

### 3. Poussez votre branche
```bash
git push origin feature/NomFonctionnalité
```

### 4. Ouvrez une Pull Request
1. Sur GitHub, cliquez **Compare & pull request**
2. Remplissez le template:
   - Lien vers l'issue (si applicable)
   - Description des changements
   - Checklist de vérification

---

## ✅ Checklist PR

Avant de soumettre:
- [ ] Code formaté avec Black
- [ ] Pas d'erreurs Flake8
- [ ] Tests ajoutés/mis à jour
- [ ] Tests locaux réussis
- [ ] Documentation mise à jour
- [ ] Messages de commit explicites
- [ ] Pas de dépendances non nécessaires

---

## 🧪 Tests

### Lancer les tests
```bash
# Tous les tests
pytest

# Test spécifique
pytest tests/test_main.py::test_video_processing

# Avec couverture
pytest --cov=. --cov-report=html
```

### Écrire un test
```python
# tests/test_example.py
import pytest
from main import process_video

def test_video_processing():
    """Test que le traitement vidéo fonctionne."""
    result = process_video("test.mp4")
    assert result is not None
    assert "output" in result

def test_invalid_path():
    """Test la gestion d'erreur pour chemin invalide."""
    with pytest.raises(FileNotFoundError):
        process_video("nonexistent.mp4")
```

---

## 📚 Documentation

### Mises à jour de doc
- `README.md`: Guide utilisateur
- `GUIDE_CAMERA_PREVIEW.md`: Prévisualisation caméra
- `CHANGELOG_v1.0.4.md`: Historique des versions
- Docstrings Python: Guides développeur

### Format Markdown
```markdown
# Titre principal
## Sous-section
### Détails

**Gras** pour les points importants
`code` pour le code inline
```bash
# Code block
```

---

## 🚀 Déploiement

Le déploiement se fait automatiquement:
1. PR mergée dans `main`
2. GitHub Actions lance les tests
3. Après succès, préparez une release

### Créer une release
```bash
# Versioning: MAJOR.MINOR.PATCH
git tag v1.0.5
git push origin v1.0.5
```

---

## 💬 Besoin d'Aide?

- **Questions**: [GitHub Discussions](https://github.com/Perito009/OnaVideoMaker/discussions)
- **Bugs**: [Issues](https://github.com/Perito009/OnaVideoMaker/issues)
- **Discord**: [Rejoignez notre serveur](https://discord.gg/...)

---

## 📄 License

En contribuant, vous acceptez que votre code soit licencié sous [MIT License](./LICENSE).

---

<div align="center">

**Merci de rendre OnaVideoMaker meilleur! 🎬**

</div>
