# CDN

## Fonctionnement du CDN

### Architecture
- Une origin unique en France (`20.40.1.2`), qui détient tous les contenus.
- Deux sites CDN, au Canada (CA) et au Japon (JP). Chaque site a un load balancer nginx et trois surrogates.
- Les deux load balancers portent la même adresse anycast `10.0.0.1`, annoncée en BGP par `cdn-ca` et `cdn-jp`. Chaque client est dirigé vers le site le plus proche au sens de BGP.
- Les surrogates ont deux interfaces : `eth1` reçoit les requêtes des clients via nginx, `eth2` sert au cluster et aux échanges avec l'origin. Les requêtes vers l'origin partent d'une adresse unicast propre au site, jamais de l'adresse anycast : sinon la réponse pourrait revenir sur l'autre site.

### Traitement d'une requête
1. Le surrogate cherche le contenu dans son cache local.
2. S'il ne l'a pas, il le demande aux autres surrogates de son site (le cluster), un par un.
3. Si aucun ne l'a, il le télécharge depuis l'origin et le met en cache.
4. Si l'origin ne l'a pas non plus, il répond 404 avec une image d'erreur.

L'en-tête `X-Cache` de la réponse indique le résultat :

| Valeur | Signification |
|---|---|
| `HIT` | copie en cache (locale ou récupérée dans le cluster) confirmée à jour par l'origin |
| `MISS` | contenu absent du site, téléchargé depuis l'origin |
| `UPDATED` | copie en cache périmée, remplacée par la nouvelle version de l'origin |
| `STALE` | origin injoignable, l'ancienne copie en cache est servie |

### Cohérence avec l'origin
- Chaque contenu a un ETag : l'empreinte SHA-256 de son contenu.
- À chaque requête servie depuis le cache, le surrogate revalide sa copie auprès de l'origin avec cet ETag :
  - réponse 304 : la copie est à jour, `HIT` ;
  - réponse 200 : nouvelle version, `UPDATED` ;
  - réponse 404 : le contenu a été supprimé de l'origin, il est retiré du cache et le client reçoit un 404.
- Il n'y a pas de durée de validité : une modification sur l'origin est visible dès la requête suivante. En contrepartie, chaque requête interroge l'origin, mais un 304 ne transporte pas le contenu.

### Politique de remplacement du cache
- Chaque surrogate a un cache de 20 Mo, stocké sur disque, qui survit aux redémarrages.
- La politique est LRU et tient compte des tailles : avant d'ajouter un contenu, les contenus les moins récemment utilisés sont supprimés jusqu'à libérer assez de place.
- Toute lecture remet le contenu en fin de file, y compris une lecture par un autre surrogate du cluster.
- Un contenu plus grand que le cache est servi mais jamais stocké.

### Gestion des contenus sur l'origin
- Ajout : `PUT` (réponse 201, ou 409 si le nom existe déjà), ou copie directe dans le dossier de l'origin. Rien n'est poussé vers les surrogates : un nouveau contenu est récupéré à sa première demande (`MISS`).
- Mise à jour : `POST` (réponse 200, ou 404 si le nom n'existe pas). Les surrogates détectent la nouvelle version à la requête suivante (`UPDATED`), sans invalidation à déclencher.
- Suppression : il n'y a pas de méthode `DELETE`. Un fichier supprimé du dossier de l'origin est retiré de chaque cache à sa prochaine demande.

### Limites connues
- `HIT` ne distingue pas une copie locale d'une copie récupérée dans le cluster. Les logs des surrogates permettent de faire la différence.
- Le cluster est limité à un site : les surrogates CA et JP ne se partagent pas leurs caches.
- Un surrogate traite une seule requête à la fois.

## Installation et déploiement

### Outils nécessaires
- Une machine Linux de préférence.
- [Docker](https://docs.docker.com/engine/install/) : moteur de conteneurs utilisé par containerlab.
- [containerlab](https://containerlab.dev/install/) : déploie la topologie décrite dans `cdn.clab.yaml`. Installation rapide :
  ```bash
  bash -c "$(curl -sL https://get.containerlab.dev)"
  ```
- `curl` et `bash`, utilisés par `test.sh`.
- Un navigateur avec l'extension ZeroOmega, pour tester depuis le navigateur (facultatif).

Points à vérifier sur l'hôte :
- un accès à internet pendant le déploiement : les images sont téléchargées et certains conteneurs installent des paquets au démarrage.
- les ports 1001 à 1004 libres : ils exposent les proxys des utilisateurs.
- sans appartenance au groupe `docker`, `demo.sh` et `test.sh` doivent être lancés avec `sudo`.

Images utilisées :

| Image | Rôle |
|---|---|
| `quay.io/frrouting/frr:10.2.1` | routeurs BGP |
| `ghcr.io/mathis-dchr/cdn:latest` | origin et surrogates (construite depuis `surrogate/Dockerfile`) |
| `nginx:alpine` | load balancers |
| `alpine:latest` | utilisateurs et switches |

L'image `ghcr.io/mathis-dchr/cdn` est reconstruite par GitHub Actions à chaque modification de `surrogate/Dockerfile` ou de `requirements.txt` sur `main`. Le nom de l'utilisateur GitHub et celui du dépôt doivent être en minuscules (kebab-case de préférence) : ghcr refuse les majuscules dans le nom d'une image.

### Construire l'image en local
Depuis la racine du projet :
```bash
docker build -t cdn:local surrogate/
docker images cdn:local   # vérifie que l'image existe
```
Pour l'utiliser, remplacer `ghcr.io/mathis-dchr/cdn:latest` par `cdn:local` dans `cdn.clab.yaml` (origin et surrogates), puis redéployer.

### Déployer le lab
Depuis la racine du projet :
```bash
sudo containerlab deploy -t cdn.clab.yaml
```
Pour vérifier que les nœuds tournent et que les sessions BGP sont établies :
```bash
sudo containerlab inspect -t cdn.clab.yaml
docker exec clab-cdn-isp-ca vtysh -c "show bgp summary"
```
En cas de conflit avec des réseaux Docker orphelins :
```bash
sudo docker network prune -f
```
Une fois le lab déployé, préparer la démonstration avec `./demo.sh start`.

### Redéployer ou arrêter le lab
```bash
sudo containerlab deploy -t cdn.clab.yaml --reconfigure   # après une modification de cdn.clab.yaml
sudo containerlab destroy -t cdn.clab.yaml                # supprime les conteneurs et les liens, garde clab-cdn/
sudo containerlab destroy -t cdn.clab.yaml --cleanup      # supprime aussi clab-cdn/
```
`clab-cdn/` contient les fichiers générés par containerlab (inventaire, clés SSH). Les configurations FRR (`router/configs/`) et les caches (`surrogate/files/`) sont montés depuis le dépôt : ils sont conservés dans les deux cas.

### Accéder à un nœud
```bash
docker exec -it clab-cdn-<noeud> sh       # shell, par exemple clab-cdn-s1-ca
docker exec -it clab-cdn-<noeud> vtysh    # configuration d'un routeur FRR
```
`eth0` est réservée par Docker et containerlab au réseau de management. Les interfaces du lab commencent à `eth1`.

Après un `write memory`, FRR réécrit `frr.conf` avec son propre compte et des droits stricts (souvent `0600`). Pour lire ou modifier les configurations depuis l'hôte, à la racine du dépôt :
```bash
sudo chown -R $USER:$USER router/configs/
```

## Accès client depuis le navigateur (ZeroOmega)
Chaque utilisateur du lab (u1-ca, u2-ca, u1-jp, u2-jp) fait tourner un proxy HTTP (tinyproxy) exposé sur l'hôte :

| Utilisateur | Proxy |
|---|---|
| u1-ca | `127.0.0.1:1001` |
| u2-ca | `127.0.0.1:1002` |
| u1-jp | `127.0.0.1:1003` |
| u2-jp | `127.0.0.1:1004` |

### Importer la configuration
1. Installer l'extension ZeroOmega.
2. Ouvrir les options de l'extension, puis `Import/Export`.
3. `Restore from file` et choisir `ZeroOmega-config.bak` à la racine du projet.

La restauration remplace toute la configuration existante de ZeroOmega.

### Utilisation
- Cliquer sur l'icône de l'extension et sélectionner le profil `switch` : seules les requêtes vers `10.0.0.1` passent par le lab, le reste de la navigation est direct.
- Pour simuler un autre utilisateur : options, profil `switch`, changer le profil de la règle `10.0.0.1`, puis `Apply changes`.
- Ouvrir `http://10.0.0.1/<contenu>` en tapant `http://` explicitement.

Sélectionner directement un profil utilisateur (`u1-jp` par exemple) fait passer toute la navigation par le lab. Les utilisateurs du lab n'ont pas accès à internet : les autres sites ne chargent plus tant que ce profil est actif.

### Problèmes courants
- Le navigateur force le HTTPS : désactiver le mode « HTTPS uniquement » ou ajouter une exception pour `10.0.0.1`.
- L'en-tête `X-Cache` ne change pas : le navigateur sert sa propre copie. Recharger avec Ctrl+F5 ou désactiver le cache dans l'onglet Réseau des outils de développement.

## Démonstration
Le script `demo.sh` prépare ou remet à zéro la démonstration (lab déployé) :
```bash
./demo.sh          # choix demandé
./demo.sh start    # démarrer une démonstration
./demo.sh reset    # remettre le projet à zéro
```

### Ajouter ses propres fichiers
Tout fichier placé dans `demo/` avant le lancement du script (images, vidéos...) est intégré à la démonstration : il est copié sur l'origin avec les fichiers de test. Les sous-dossiers ne sont pas gérés.

### Commandes manuelles
Charger le contenu de `demo/` sur l'origin :
```bash
docker cp demo/. clab-cdn-origin:/files/
```

Vider le cache de tous les surrogates :
```bash
for s in s1-ca s2-ca s3-ca s1-jp s2-jp s3-jp; do docker exec clab-cdn-$s sh -c 'rm -f /files/data/*'; done
```

## Guide de démonstration
Les tests se font lab déployé, après `./demo.sh start`, du point de vue de `u1-ca`. Deux façons de faire les requêtes :
- Navigateur avec ZeroOmega : profil `switch` avec la règle `10.0.0.1` vers `u1-ca`, puis ouvrir `http://10.0.0.1/<contenu>`. L'en-tête `X-Cache` est visible dans l'onglet Réseau des outils de développement.
- Script `test.sh` :
  ```bash
  ./test.sh request <contenu> [utilisateur]   # code HTTP et X-Cache, u1-ca par défaut
  ./test.sh cache [site]                      # contenus en cache sur chaque surrogate, ca par défaut
  ```

Ne pas utiliser `curl -I` : les requêtes `HEAD` sont refusées (405).

### 1. Anycast BGP : chaque client va vers le site le plus proche
```bash
docker exec clab-cdn-u1-ca traceroute -n 10.0.0.1   # passe par isp-ca (10.30.1.1) puis cdn-ca (10.30.3.2)
docker exec clab-cdn-u1-jp traceroute -n 10.0.0.1   # passe par isp-jp (30.30.1.1) puis cdn-jp (30.30.3.2)
./test.sh request jeu_connu.bin
docker logs --tail 1 clab-cdn-lb-ca                 # la requête apparaît sur le load balancer CA
```

### 2. Fichier présent en cache
```bash
./test.sh request jeu_connu.bin      # X-Cache: HIT
docker logs --tail 1 clab-cdn-origin # "GET /jeu_connu.bin" 304 : revalidation, sans renvoi du contenu
```

### 3. Remplacement du cache (LRU)
À faire juste après `./demo.sh start` : chaque surrogate contient alors les trois fichiers préchargés (19 Mo sur 20).
```bash
./test.sh cache
./test.sh request jeu_rare.bin      # X-Cache: MISS
./test.sh cache                     # sur un surrogate, jeu_rare.bin a remplacé jeu_commun2.bin
./test.sh request jeu_commun2.bin   # X-Cache: HIT, jamais MISS tant qu'un surrogate du site le possède
```

### 4. Fichier plus grand que le cache
```bash
./test.sh request jeu_lourd.bin   # X-Cache: MISS
./test.sh request jeu_lourd.bin   # X-Cache: MISS à nouveau, le fichier (30 Mo) n'est jamais stocké
./test.sh cache
```

### 5. Fichier absent du cache local mais présent dans le cluster
```bash
docker exec clab-cdn-s3-ca curl -s -o /dev/null http://localhost/jeu_ancien.bin   # chargé dans s3-ca uniquement
./test.sh request jeu_ancien.bin   
./test.sh request jeu_ancien.bin                      # X-Cache: HIT
docker logs clab-cdn-s3-ca 2>&1 | grep /cluster/      # "GET /cluster/jeu_ancien.bin" 200 : s3-ca a fourni le fichier
./test.sh cache                                       # le fichier est maintenant sur deux surrogates
```

### 6. Nouveau contenu sur l'origin
```bash
echo "version 1" | docker exec -i clab-cdn-origin curl -s -w "%{http_code}\n" -X PUT --data-binary @- http://localhost/version.txt   # 201
echo "version 1" | docker exec -i clab-cdn-origin curl -s -w "%{http_code}\n" -X PUT --data-binary @- http://localhost/version.txt   # 409 : le nom existe déjà
./test.sh request version.txt   # X-Cache: MISS, récupéré sur l'origin
./test.sh request version.txt   # X-Cache: HIT
```

### 7. Mise à jour d'un contenu déjà en cache
```bash
echo "version 2" | docker exec -i clab-cdn-origin curl -s -w "%{http_code}\n" -X POST --data-binary @- http://localhost/version.txt  # 200
./test.sh request version.txt                                # X-Cache: UPDATED
curl -s -x http://127.0.0.1:1001 http://10.0.0.1/version.txt # version 2
./test.sh request version.txt                                # X-Cache: HIT
```

### 8. Suppression d'un contenu sur l'origin
```bash
docker exec clab-cdn-origin rm /files/version.txt
./test.sh request version.txt   # 404, et le surrogate retire le fichier de son cache
./test.sh cache
```

### 9. Fichier inexistant
```bash
./test.sh request inexistant.png   # 404
```
Dans le navigateur, une image d'erreur s'affiche à la place du contenu.

### 10. Résilience
Panne de surrogates : nginx bascule sur ceux qui restent, et le cluster reste joignable par `eth2`.
```bash
docker exec clab-cdn-s1-ca ip link set eth1 down
docker exec clab-cdn-s2-ca ip link set eth1 down
./test.sh request jeu_connu.bin    # HIT, servi par s3-ca (la première requête peut prendre quelques secondes)
docker logs --tail 3 clab-cdn-s3-ca
docker exec clab-cdn-s1-ca ip link set eth1 up
docker exec clab-cdn-s2-ca ip link set eth1 up
```

Panne d'un site : le site CA retire l'adresse anycast de BGP, et les clients CA basculent vers le site JP.
```bash
docker exec clab-cdn-cdn-ca ip link set eth2 down
docker exec clab-cdn-isp-ca vtysh -c "show ip bgp 10.0.0.0/24"   # seuls des chemins se terminant par 3040 (JP) restent
docker exec clab-cdn-u1-ca traceroute -n 10.0.0.1                # passe maintenant par le site JP
./test.sh request jeu_connu.bin                                  # servi par le site JP
docker logs --tail 1 clab-cdn-lb-jp
docker exec clab-cdn-cdn-ca ip link set eth2 up
```

Origin injoignable : à faire après `./demo.sh start`.
```bash
docker exec clab-cdn-cdn-fr ip link set eth2 down
./test.sh request jeu_connu.bin    # X-Cache: STALE, l'ancienne copie est servie
./test.sh request jeu_ancien.bin   # 404 : le fichier n'est en cache nulle part dans le site
docker exec clab-cdn-cdn-fr ip link set eth2 up
```
