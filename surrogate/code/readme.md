# Variables d'environnements

## Surrogate
- TYPE: **surrogate**
- PORT: port du surrogate (80 par défaut)
- CACHE_SIZE: taille du cache en octets (256 Mo par défaut, 20 Mo dans la topologie cdn)
- ORIGIN_URL: adresse URL de l'origin
- CACHE_DIR: chemin où est stocké le cache
- CLUSTER_IFACE: interface utilisée pour découvrir les autres surrogates du cluster (eth1 par défaut, eth2 dans la topologie cdn)

## Origin
- TYPE: **origin**
- PORT: port de l'origin
- FILES_DIR: chemin sur l'origin où sont stockés les fichiers

# Interfaces des surrogates
- eth1 : réseau du load balancer, reçoit les requêtes des clients relayées par nginx
- eth2 : réseau VPN, utilisé pour le cluster et pour joindre l'origin (route par défaut)

Les requêtes vers l'origin ne doivent jamais partir de l'adresse anycast 10.0.0.1 : la réponse pourrait revenir sur un autre site.

# Tester notre code
- Déployer depuis la racine du projet : `sudo containerlab deploy -t cdn.clab.yaml`

## Vision utilisateur
- Proxy HTTP dans le navigateur : localhost, port 1001 (u1-ca), 1002 (u2-ca), 1003 (u1-jp) ou 1004 (u2-jp)
- Avec curl, utiliser 127.0.0.1 et non localhost (tinyproxy n'écoute qu'en IPv4) : `curl -i -x http://127.0.0.1:1003 http://10.0.0.1/<contenu>`
- Faire des requêtes de la forme : http://10.0.0.1/<contenu>
- L'en-tête X-Cache indique HIT, MISS, UPDATED ou STALE

## Vision producteur de contenu
- Les fichiers de l'origin sont dans `surrogate/files/origin/` sur l'hôte, sans sous-dossier
- Pour ajouter du contenu : `docker exec -i clab-cdn-origin curl -i -X PUT --data-binary @- http://localhost/<contenu> < <fichier>`
- Pour mettre à jour : `docker exec -i clab-cdn-origin curl -i -X POST --data-binary @- http://localhost/<contenu> < <fichier>`
