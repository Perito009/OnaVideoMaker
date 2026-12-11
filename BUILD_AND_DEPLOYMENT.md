# Build et release Windows — OnaVideoMaker 1.4.0

## Préparation

- Utiliser Windows, Python 3.11, FFmpeg fonctionnel et Inno Setup 6.
- Installer les dépendances verrouillées dans l'environnement Python sélectionné :
  `python -m pip install --require-hashes -r requirements-dev.txt`.
- Après toute modification de `requirements.in` ou `requirements-dev.in`, régénérer les
  verrous avec :
  `uv pip compile --universal --python-version 3.11 --generate-hashes -o requirements.txt requirements.in`
  et
  `uv pip compile --universal --python-version 3.11 --generate-hashes -o requirements-dev.txt requirements-dev.in`.
- Auditer les dépendances avec `pip-audit -r requirements.txt` et
  `pip-audit -r requirements-dev.txt`, puis vérifier `python -m pip check`.
- La CI régénère les verrous et échoue s'ils ne correspondent plus aux fichiers
  `.in`.
- Vérifier les droits et les licences des composants redistribués, notamment FFmpeg
  et ses bibliothèques. Le binaire FFmpeg local annonce `--enable-gpl` ; son
  utilisation et sa redistribution nécessitent une vérification des obligations
  applicables, y compris les licences et le code source correspondant. Ne pas
  publier avant cette vérification.

## Contrôles et build

```powershell
python -m pip install --require-hashes -r requirements-dev.txt
python -m pip check
pip-audit -r requirements.txt
pip-audit -r requirements-dev.txt
python -m pytest tests\test_llm_providers.py tests\test_render_quality.py tests\test_lol_events.py -q
.\build.ps1 -OutputDirectory dist-v1.4.0
```

Le dossier de sortie doit être nouveau ou ne contenir aucun des éléments produits
par le build. Le script refuse de remplacer un build existant et ne supprime pas
les fichiers précédents. Il utilise `.buildvenv` s'il existe, sinon `python` ;
`-Python` permet de sélectionner un autre interpréteur dans lequel les dépendances
sont déjà installées. Un environnement dédié évite d'embarquer des paquets sans
rapport avec l'application.

Le build produit le dossier `OnaVideoMaker`, `OnaVideoMaker-Windows.zip` et
`OnaVideoMaker-Setup.exe`. Qt Multimedia et son plugin FFmpeg sont inclus dans
les deux distributions ; aucune installation séparée n'est nécessaire. Le build
vérifie leur présence avant de créer les archives. Il n'inclut ni mèmes, bruitages, musiques, ni
descriptions personnelles provenant du dossier `assets`. Les utilisateurs
ajoutent leurs propres médias après installation.

## Vérification avant publication

1. Inspecter le contenu de l'archive et de l'installateur, y compris les licences.
2. Installer sur un autre PC Windows, démarrer l'application et vérifier les modes
   Gaming et Montage normal, le cadrage, l'aperçu et les messages d'erreur.
3. Traiter une courte VOD avec un vrai fournisseur LLM, écouter et regarder les
   clips ; tester une fois sans musique et une fois avec une piste autorisée.
4. Vérifier la détection LoL si elle fait partie de la release, ainsi que la
   conservation des fichiers utilisateur lors d'une mise à jour et désinstallation.
5. Vérifier que la version affichée, l'installateur et le tag concordent.
6. Sur un PC sans Python, tester l'éditeur visuel (lecture vidéo comprise) et un
   premier montage avec Internet, car le modèle Whisper est téléchargé à ce moment.

## Publication et retour arrière

Après validation du code et des droits de redistribution, envoyer le tag `v1.4.0`
sur le commit approuvé. Le workflow GitHub vérifie le tag et les tests, construit
les deux archives, puis crée une **release en brouillon**. Vérifier le brouillon
et ses fichiers avant de le publier manuellement.

Conserver l'installateur de la version précédente et sauvegarder les réglages et
données utilisateur avant toute mise à jour. En cas de problème après publication,
retirer ou signaler la release concernée et proposer la version précédente après
avoir vérifié sa compatibilité avec les données existantes. Ce retour arrière
n'est pas automatisé.
