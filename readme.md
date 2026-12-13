# CDN

## Contenu de démonstration
Les fichiers de test se placent dans `demo/`, sans sous-dossier. Ce dossier n'est pas versionné : le créer avec `mkdir -p demo` si besoin.

Charger le contenu de `demo/` sur l'origin (lab déployé) :
```bash
docker cp demo/. clab-cdn-origin:/files/
```

Vider le cache de tous les surrogates :
```bash
for s in s1-ca s2-ca s3-ca s1-jp s2-jp s3-jp; do docker exec clab-cdn-$s sh -c 'rm -f /files/data/*'; done
```
