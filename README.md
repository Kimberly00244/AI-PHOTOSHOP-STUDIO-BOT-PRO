# AI-PHOTOSHOP-STUDIO-BOT-PRO

Prototype initial du bot de retouche photo accessible depuis un navigateur Android.

## Fonctions du prototype
- Import de 1 à 10 photos par lot.
- Prévisualisation après corrections globales légères.
- Validation explicite avant export JPEG.
- Pas de génération d'image, remplacement, ajout ou retrait d'éléments.

## Formats
JPEG, PNG, WebP, TIFF et BMP via Pillow. Les RAW nécessitent rawpy/LibRaw et dépendent du modèle d'appareil et du fichier. La compatibilité de tous les RAW n'est pas garantie.

## Lancement local
Python 3.11 recommandé.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Puis ouvrir http://127.0.0.1:8000.

## Limites actuelles
Ce dépôt contient un prototype de développement, pas un service en ligne prêt pour des clients. Il manque l'hébergement sécurisé, l'authentification, le stockage durable, le nettoyage des fichiers temporaires, la gestion avancée des profils couleur/EXIF et une chaîne RAW professionnelle calibrée. Les corrections automatiques sont modestes et doivent être testées avant usage commercial. Les originaux ne sont pas écrasés par le prototype.
