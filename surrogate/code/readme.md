# Variables d'environnements
## Surrogate
- TYPE: **surrogate**
- PORT: port du surrogate
- CACHE_SIZE: taille du cache
- ORIGIN_URL: adresse URL de l'origin
- CACHE_DIR: chemin où est stocké le cache

## Origin
- TYPE: **origin**
- PORT: port de l'origin
- FILES_DIR: chemin sur l'origin où sont stockés les fichiers

# Tester notre code
- sudo ip link add name br-cdn type bridge
- Déployer cdn-complet

## Vision utilisateur
- Proxy depuis le navigateur avec le port 1003
- Faire des requêtes de la forme : http://29.40.2.2/+contenu

## Vision producteur de contenu
- Rentrer dans le conteneur : docker exec -it clab-cdn-complet-pc1 bash
- Pour ajouter du contneu : curl -X PUT --data-binary @contenu http://27.40.2.2/+contenu -i
- Pour mettre à jour : curl -X POST --data-binary @contenu http://27.40.2.2/+contenu -i
- Faire des requêtes de la forme : http://29.40.2.2/+contenu