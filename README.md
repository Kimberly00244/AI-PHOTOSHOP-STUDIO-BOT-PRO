# AI-PHOTOSHOP-STUDIO-BOT-PRO

Bot de retouche photo pilotable depuis un navigateur Android. Version prototype 0.2.

## Objectif de retouche
Le moteur propose une base automatique de style studio et des commandes inspirées des outils de développement RAW de Lightroom : exposition, contraste, hautes lumières, ombres, blancs, noirs, température, teinte, vibrance, saturation, clarté et netteté.

Les réglages sont globaux et non génératifs. Le prototype ne remplace, n'ajoute ni ne supprime volontairement aucun objet et ne modifie pas volontairement la géométrie du visage, du corps, des vêtements ou du décor. Les originaux ne sont pas écrasés.

## Fonctions
- Import de 1 à 10 photos par lot.
- Aperçu avant export.
- Réglages automatiques de départ, modifiables avant traitement.
- Validation explicite avant export JPEG.
- JPEG, PNG, WebP, TIFF et BMP via Pillow.
- Certains RAW via rawpy/LibRaw, selon l'appareil et la version des bibliothèques.

## Lancement local
Python 3.11 recommandé.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Ouvrir http://127.0.0.1:8000.

## Limites à ne pas oublier
Cette version est un prototype technique, pas encore un moteur professionnel équivalent à Lightroom ni un service en ligne prêt pour les clients. Les corrections sont des opérations globales simplifiées, sans profils caméra/objectif certifiés, traitement couleur 16/32 bits complet, masques locaux intelligents, réduction avancée du bruit, correction optique ou épreuvage ICC. La conversion RAW actuelle est une base de développement et ne garantit pas tous les modèles. Le service doit être testé sur des séries de photos réelles et déployé avec stockage temporaire sécurisé, authentification, sauvegardes et nettoyage automatique avant toute utilisation commerciale.
