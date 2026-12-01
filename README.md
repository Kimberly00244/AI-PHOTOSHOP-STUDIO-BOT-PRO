# AI-PHOTOSHOP-STUDIO-BOT-PRO

Prototype de retouche photo accessible depuis un navigateur Android.

## Fonctions du prototype
- Import de 1 à 10 photos par lot (12 Mo maximum par photo, 60 Mo par lot).
- Réglages globaux inspirés de Lightroom : exposition, contraste, hautes lumières, ombres, blancs, noirs, température, teinte, vibrance, saturation, clarté et netteté.
- Aperçu et validation obligatoire avant export JPEG.
- Clé privée d'accès via la variable d'environnement BOT_ACCESS_KEY.
- Les aperçus temporaires expirent après 30 minutes.
- Aucun outil génératif : pas de remplacement, ajout ou retrait volontaire d'éléments.

## Formats
JPEG, PNG, WebP, TIFF et BMP via Pillow. Certains RAW sont décodés via rawpy/LibRaw selon le modèle d'appareil et le fichier. La prise en charge de tous les RAW n'est pas garantie.

## Déploiement Render
Le fichier render.yaml configure un Web Service gratuit pour les essais.
1. Créer un compte Render et connecter GitHub.
2. Choisir New > Blueprint, puis sélectionner ce dépôt.
3. Vérifier le service proposé et lancer le déploiement.
4. Dans les variables d'environnement du service, définir BOT_ACCESS_KEY avec une longue clé privée. Ne jamais publier cette clé dans GitHub.
5. Attendre le statut Live, puis ouvrir l'URL onrender.com.

## Lancement local
Python 3.11 recommandé.
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export BOT_ACCESS_KEY='une-cle-privee-longue'
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```
Puis ouvrir http://127.0.0.1:8000.

## Limites et sécurité
Cette version est un prototype, pas un service professionnel prêt pour les clients. Le moteur applique des corrections globales simplifiées, sans profils caméra/objectif calibrés, masques locaux, réduction avancée du bruit, correction optique ni gestion complète des couleurs ICC. Le décodage RAW dépend de LibRaw. Le service conserve les aperçus en mémoire, non sur un stockage durable ; ils peuvent disparaître au redémarrage. Le plan gratuit Render se met en veille après 15 minutes sans trafic et son système de fichiers est éphémère. Ne pas y traiter de photos clients confidentielles ni l'utiliser en production avant ajout d'un stockage sécurisé, d'une authentification renforcée, de tests et d'une infrastructure adaptée.
