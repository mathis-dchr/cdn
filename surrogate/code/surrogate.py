"""
Handler du surrogate
"""

import mimetypes
from cache import Cache
from urllib.parse import unquote, quote # Gére rles caractères spéciaux au format URL
import urllib.request # Pour faire une requête HTTP (surrogate devient un client de l'origin)
import urllib.error # Pour catch les error, origin éteint, 404..
import os
import traceback
import time

from common import BaseHandler
from cache import Cache
import cluster

# Par défaut adresse locale
ORIGIN_URL = os.environ.get("ORIGIN_URL", "http://localhost:8000")
cache = Cache()

# Warm-up : liste des contenus à précharger, séparés par des virgules (variable d'env)
WARM_FILES = [f.strip() for f in os.environ.get("WARM_FILES", "").split(",") if f.strip()]


def fetch_from_origin(nom):
    """
    Surrogate demande le fichier à l'origin

    Parameters:
        nom: identifiant du fichier à récupérer
    
    Return:
        Si l'origin a le contenu: (contenu, tag)
        Sinon: (None, None)
    """
    try:
        # Comme un navigateur, un GET vers l'origin
        with urllib.request.urlopen(f"{ORIGIN_URL}/{quote(nom)}", timeout=10) as rep:
            contenu = rep.read() # Le fichier
            tag = rep.headers.get("ETag", "").strip('"') # Son ETag sans les guillemets
    except (urllib.error.URLError, OSError):
        # 404 (l'origin n'a pas le fichier) ou origin éteint/injoignable : dans les deux cas on abandonne
        return None, None
    return contenu, tag


def warm(retries=30, delay=5):
    """
    Préchauffe le cache au démarrage avec les contenus de WARM_FILES
    Du moins important au plus important (LRU : le dernier ajouté est supprimé en dernier)
    """
    for nom in WARM_FILES:
        if cache.get_tag(nom) is not None:  # Si déjà là (cache persistant)
            print(f"[warm] {nom} déjà en cache", flush=True)
            continue
        for _ in range(retries):  # Le réseau/BGP peuvent ne pas être prêts
            contenu, tag = fetch_from_origin(nom)
            if contenu is not None:
                cache.add(nom, len(contenu), tag, contenu)
                print(f"[warm] {nom} chargé ({len(contenu)} octets)", flush=True)
                break
            time.sleep(delay)
        else:
            print(f"[warm] {nom} introuvable, on passe", flush=True)

class SurrogateHandler(BaseHandler):

    def do_GET(self):
        """
        Envoie le contenu demandé à l'utilisateur si trouvé
        """
        try:
            self._handle_get()
        except Exception:
            traceback.print_exc()
            raise

    def _handle_get(self):
        # Requete de la part d'un surrogate
        if self.path.startswith("/cluster"):
            # On essaye de récupérer le contenu sur le cache
            contenu = cache.get(self.path[9:]) # [9:] on enlève '/cluster/' du chemin
            if contenu is None: # Contenu non trouvé sur le cluster
                self.send_error(404)
            else:
                # Trouve le type tout seul
                type_mime = mimetypes.guess_type(self.path[9:])[0] or "application/octet-stream"

                # Renvoie le contenu au user
                self._send_content(type_mime, contenu)

        # Requete de la part d'un user
        else:
            content_name = self.path[1:] # [1:] pour enlever le premier slash
            # On récupère le contenu
            contenu = cache.get(content_name)

            # Si non présent dans le cache, on cherche dans le cluster
            if contenu is None:
                all_surrogate = cluster.lister_surrogate()
                i = 0
                while contenu is None and i < len(all_surrogate):
                    contenu, tag = cluster.ask_surrogate(all_surrogate[i], content_name)
                    i += 1

                # Contenu pas dans le cluster, on va chercher dans l'origin
                if contenu is None:
                    etat = "MISS"
                    contenu, tag = fetch_from_origin(content_name)
                    if contenu is None: # L'origin non plus, ou il est éteint -> 404
                        return self.send_error(404)
                    # Rangé dans le cache pour la prochaine fois
                    cache.add(content_name, len(contenu), tag, contenu)
                
                else: # Contenu trouvé dans le cluster
                    taille = len(contenu)
                    # On rajoute le contenu dans le cache
                    cache.add(content_name, taille, tag, contenu)
                    # Trouve le type tout seul
                    type_mime = mimetypes.guess_type(content_name)[0] or "application/octet-stream"

                    statut, nouveau, nouveau_tag = self.revalidate_with_origin(content_name, cache.get_tag(content_name))
                    if statut == "FRESH":       # 304 : notre copie est à jour
                        etat = "HIT"
                    elif statut == "UPDATED":   # 200 : nouvelle version, on remplace
                        etat = "UPDATED"
                        contenu = nouveau
                        cache.add(content_name, len(contenu), nouveau_tag, contenu)
                    elif statut == "GONE":      # 404 : supprimé sur l'origin
                        cache.remove(content_name)
                        return self.send_error(404)
                    else:                       # origin injoignable : on sert l'ancienne copie
                        etat = "STALE"

                    # On renvoie le contenu au client, avec un header qui dit HIT ou MISS
                    type_mime = mimetypes.guess_type(content_name)[0] or "application/octet-stream" # Trouve le type tout seul
                    self.send_response(200)
                    self.send_header("Content-Type", type_mime)
                    self.send_header("Content-Length", str(len(contenu)))
                    self.send_header("X-Cache", etat)
                    self.end_headers()
                    self.wfile.write(contenu) # Renvoie le contenu au user

            else: # Contenu présent dans le cache
                # Trouve le type tout seul
                type_mime = mimetypes.guess_type(self.path[1:])[0] or "application/octet-stream"

                statut, nouveau, nouveau_tag = self.revalidate_with_origin(content_name, cache.get_tag(content_name))
                if statut == "FRESH":       # 304 : notre copie est à jour
                    etat = "HIT"
                elif statut == "UPDATED":   # 200 : nouvelle version, on remplace
                    etat = "UPDATED"
                    contenu = nouveau
                    cache.add(content_name, len(contenu), nouveau_tag, contenu)
                elif statut == "GONE":      # 404 : supprimé sur l'origin
                    cache.remove(content_name)
                    return self.send_error(404)
                else:                       # origin injoignable : on sert l'ancienne copie
                    etat = "STALE"

                # On renvoie le contenu au client, avec un header qui dit HIT ou MISS
                type_mime = mimetypes.guess_type(content_name)[0] or "application/octet-stream" # Trouve le type tout seul
                self.send_response(200)
                self.send_header("Content-Type", type_mime)
                self.send_header("Content-Length", str(len(contenu)))
                self.send_header("X-Cache", etat)
                self.end_headers()
                self.wfile.write(contenu) # Renvoie le contenu au user


    def revalidate_with_origin(self, nom, tag):
        """
        Surrogate demande à l'origin si le contenu est à jour

        Parameters:
            nom: Identifiant du contenu à vérifier
            tag: Tag du contenu à vérifier

        Return: (statut, contenu_a_jour, nouveau_tag)

        Valeurs du statut:
            FRESH: 304, notre copie est bonne
            UPDATED: 200, nouvelle version
            GONE: 404, le fichier n'existe plus
            UNREACHABLE: origin éteint / erreur
        """
        
        req = urllib.request.Request(
            f"{ORIGIN_URL}/{quote(nom)}",
            headers={"If-None-Match": f'"{tag}"'},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as rep:
                return "UPDATED", rep.read(), rep.headers.get("ETag", "").strip('"')
        except urllib.error.HTTPError as e:   # AVANT URLError (HTTPError en hérite)
            if e.code == 304:
                return "FRESH", None, None
            if e.code == 404:
                return "GONE", None, None
            return "UNREACHABLE", None, None
        except (urllib.error.URLError, OSError):
            return "UNREACHABLE", None, None
