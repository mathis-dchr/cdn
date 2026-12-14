# Variables d'environnements

## Surrogate
- TYPE: **surrogate**
- PORT: port du surrogate (80 par défaut)
- CACHE_SIZE: taille du cache en octets (256 Mo par défaut, 20 Mo dans la topologie cdn)
- ORIGIN_URL: adresse URL de l'origin
- CACHE_DIR: chemin où est stocké le cache
- CLUSTER_IFACE: interface utilisée pour découvrir les autres surrogates du cluster (eth1 par défaut, eth2 dans la topologie cdn)
- CLUSTER_SCAN_TTL: durée en secondes pendant laquelle la liste des surrogates du cluster est réutilisée (60 par défaut)

## Origin
- TYPE: **origin**
- PORT: port de l'origin
- FILES_DIR: chemin sur l'origin où sont stockés les fichiers

# Interfaces des surrogates
- eth1 : réseau du load balancer, reçoit les requêtes des clients relayées par nginx
- eth2 : réseau VPN, utilisé pour le cluster et pour joindre l'origin (route par défaut)

Les requêtes vers l'origin ne doivent jamais partir de l'adresse anycast 10.0.0.1 : la réponse pourrait revenir sur un autre site.

# Déploiement et tests
Voir le `readme.md` à la racine du projet.
