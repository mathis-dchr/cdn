# CDN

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
2. Ouvrir les options de l'extension, puis **Import/Export**.
3. **Restore from file** et choisir `ZeroOmega-config.bak` à la racine du projet.

La restauration remplace toute la configuration existante de ZeroOmega.

### Utilisation
- Cliquer sur l'icône de l'extension et sélectionner le profil `switch` : seules les requêtes vers `10.0.0.1` passent par le lab, le reste de la navigation est direct.
- Pour simuler un autre utilisateur : options, profil `switch`, changer le profil de la règle `10.0.0.1`, puis **Apply changes**.
- Ouvrir `http://10.0.0.1/<contenu>` en tapant `http://` explicitement.

Sélectionner directement un profil utilisateur (`u1-jp` par exemple) fait passer toute la navigation par le lab. Les utilisateurs du lab n'ont pas accès à Internet : les autres sites ne chargent plus tant que ce profil est actif.

### Problèmes courants
- Le navigateur force le HTTPS : désactiver le mode « HTTPS uniquement » ou ajouter une exception pour `10.0.0.1`.
- L'en-tête `X-Cache` ne change pas : le navigateur sert sa propre copie. Recharger avec Ctrl+F5 ou désactiver le cache dans l'onglet Réseau des outils de développement.

## Contenu de démonstration
Les fichiers de test se placent dans `demo/`, sans sous-dossier. Le contenu de ce dossier n'est pas versionné.

Charger le contenu de `demo/` sur l'origin (lab déployé) :
```bash
docker cp demo/. clab-cdn-origin:/files/
```

Vider le cache de tous les surrogates :
```bash
for s in s1-ca s2-ca s3-ca s1-jp s2-jp s3-jp; do docker exec clab-cdn-$s sh -c 'rm -f /files/data/*'; done
```
