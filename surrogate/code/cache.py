"""
Gestion du cache sur les surrogates
"""

import json
import os
from collections import OrderedDict

# Variables d'environnement
TAILLE_CACHE = int(os.environ.get("CACHE_DIR", 256 * 1024 * 1024))
TAILLE_CACHE = 256 * 1024 * 1024
CACHE_DIR = os.environ.get("CACHE_DIR", "/cache")

# Constantes stockant les chemins
CHEMIN_INDEX = os.path.join(CACHE_DIR, "index.json")
CHEMIN_CACHE = os.path.join(CACHE_DIR, "data")

class Cache:
    """
    Gère le cache et les index
    """
    def __init__(self):
        # Si le dossier cache n'existe pas, on le créée:
        os.makedirs(CHEMIN_CACHE, exist_ok=True)
        # Chargement (premier lancement ou index corrompu : cache vide)
        try:
            with open(CHEMIN_INDEX) as f:
                self.cache = OrderedDict(json.load(f))
        except (FileNotFoundError, json.JSONDecodeError):
            self.cache = OrderedDict()

        # Verifie que l'index est bien à jour vis à vis du cache à chaque lancement du script

        # Entrées dans l'index mais fichier absent du disque
        for nom in [n for n, v in self.cache.items() if not os.path.exists(v["path"])]:
            del self.cache[nom]

        # Fichiers sur le disque mais absents de l'index
        fichiers_connus = {os.path.basename(v["path"]) for v in self.cache.values()}
        for fichier in os.listdir(CHEMIN_CACHE):
            if fichier not in fichiers_connus:
                os.remove(os.path.join(CHEMIN_CACHE, fichier))

        self.used = sum(v["size"] for v in self.cache.values())
        self.save()

    def save(self):
        """
        Sauvegarde les index dans un json.
        """
        # On enregistre dans un .temp pour éviter de perdre des données en cas d'erreur
        tmp = CHEMIN_INDEX + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.cache, f)

        # On remplace le fichier.json par le .tmp juste créé
        os.replace(tmp, CHEMIN_INDEX)

    def add(self, nom, taille, tag, contenu):
        """
        Ajoute un nouveau contenu

        Parameters
            nom: nom du contenu à ajouter
            taille: taille du contenu à ajouter
            tag: tag du contenu à ajouter
            contenu: le contenu
        """
        if nom in self.cache:   # remplacement : on retire l'ancienne version d'abord
            self.remove(nom)

        # On enregistre pas dans le cache si la taille est trop grande
        if taille <= TAILLE_CACHE:
            # On libère la place nécessaire pour le nouveau contenu
            self.delete(taille)

            # On sauvegarde dans le cache le nouveau contenu
            chemin = CHEMIN_CACHE+"/"+nom
            with open(chemin, "wb") as f:
                f.write(contenu)

            # Mise à jour de l'index
            self.cache[nom] = {'path': chemin, "size":taille, "tag": tag}
            self.used += taille
            
            self.save()
            
    def delete(self, taille_necessaire):
        """
        Suppression avec size aware

        Parameters
            taille_necessaire: taille qui doit être disponible sur le
            cache
        """
        while self.used + taille_necessaire > TAILLE_CACHE:
            _, meta = self.cache.popitem(last=False)
            self.used -= meta["size"]
            try:
                os.remove(meta["path"])
            except FileNotFoundError:
                pass

    def hit(self, nom):
        """
        LRU, lorsqu'un fichier est demandé, il repasse à la fin

        Parameters
            nom: nom du contenu demandé
        """
        self.cache.move_to_end(nom)
        self.save()

    def new_tag(self, nom, new_tag, new_size):
        """
        Met à jour le tag en cas de maj du contenu

        Parameters
            nom: nom du contenu
            new_tag: tag du contenu à jour
            new_size: taille du contenu à jour
        """
        self.cache[nom]["tag"] = new_tag
        self.cache[nom]["size"] = new_size
        self.save()

    def get(self, nom):
        """
        Renvoie le contenu en mettant à jour l'index

        Parameters
            nom: nom du contenu à renvoyer

        Return
            Retourn le contenu demandé
        """
        # Récupération des métadonnées
        meta = self.cache.get(nom)
        if meta is None: # contenu non trouvé dans l'index
            return None

        # Récupération du contenu dans le cache
        chemin = meta["path"]
        try:
            with open(chemin, 'rb') as f:
                contenu = f.read()
        except FileNotFoundError:
            # fichier disparu du disque : on retire l'entrée fantôme
            self.used -= self.cache.pop(nom)["size"]
            self.save()
            return None
        # Mise à jour de l'index
        self.hit(nom)
        return contenu

    def get_tag(self, nom):
        """
        Renvoie le tag d'un contenu en cache, ou None

        Parameters
            nom: nom du contenu

        Return
            Le tag du contenu si trouvé
            None sinon
        """
        meta = self.cache.get(nom)
        if meta:
            return meta["tag"]
        else:
            return None

    def remove(self, nom):
        """
        Retire un contenu du cache (disque + index)

        Parameters
            nom: nom du contenu
        """
        meta = self.cache.pop(nom, None)
        if meta:
            self.used -= meta["size"]
            try:
                os.remove(meta["path"])
            except FileNotFoundError:
                pass
            self.save()