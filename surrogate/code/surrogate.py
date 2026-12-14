"""
Handler du surrogate
"""

import mimetypes
from urllib.parse import quote, unquote # Gère les caractères spéciaux au format URL
import urllib.request # Pour faire une requête HTTP (surrogate devient un client de l'origin)
import urllib.error # Pour catch les error, origin éteint, 404..
import os
import traceback

from common import BaseHandler
from cache import Cache
import cluster

# Par défaut adresse locale
ORIGIN_URL = os.environ.get("ORIGIN_URL", "http://localhost:8000")
cache = Cache()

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
        if self.path.startswith("/cluster/"):
            content_name = self._content_name("/cluster/")
            contenu = cache.get(content_name)
            if contenu is None: # Contenu non trouvé sur le cluster
                return self.send_error(404)
            type_mime = mimetypes.guess_type(content_name)[0] or "application/octet-stream"
            # L'ETag permet au surrogate demandeur de revalider sa copie (304) sans la retélécharger.
            return self._send_content(type_mime, contenu, {"ETag": f'"{cache.get_tag(content_name)}"'})

        # Requete de la part d'un user
        content_name = self._content_name("/")
        # Pas de sous-dossier : le cache range chaque contenu à plat dans data/
        if content_name == "" or "/" in content_name:
            return self.send_error(404)
        contenu = cache.get(content_name)
        tag = cache.get_tag(content_name)

        # Si non présent dans le cache, on cherche dans le cluster
        if contenu is None:
            contenu, tag = self._fetch_from_cluster(content_name)

            # Contenu pas dans le cluster, on va chercher dans l'origin
            if contenu is None:
                contenu, tag = self.fetch_from_origin(content_name)
                if contenu is None: # L'origin non plus, ou il est éteint -> 404
                    return self.send_error(404)
                cache.add(content_name, len(contenu), tag, contenu)
                return self._send_to_client(content_name, contenu, "MISS")

            cache.add(content_name, len(contenu), tag, contenu)

        self._revalidate_and_send(content_name, contenu, tag)

    def _content_name(self, prefix):
        """
        Extrait le nom du contenu de l'URL : décodé, sans paramètres, sans le préfixe
        """
        return unquote(self.path.split("?")[0])[len(prefix):]

    def _fetch_from_cluster(self, content_name):
        """
        Demande le contenu aux autres surrogates du cluster, un par un

        Return:
            Si un surrogate a le contenu: (contenu, tag)
            Sinon: (None, None)
        """
        for address in cluster.lister_surrogate():
            contenu, tag = cluster.ask_surrogate(address, content_name)
            if contenu is not None:
                return contenu, tag
        return None, None

    def _revalidate_and_send(self, content_name, contenu, tag):
        """
        Revalide une copie en cache auprès de l'origin, puis l'envoie au client
        """
        statut, nouveau, nouveau_tag = self.revalidate_with_origin(content_name, tag)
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
        self._send_to_client(content_name, contenu, etat)

    def _send_to_client(self, content_name, contenu, etat):
        """
        Envoie le contenu au client, avec l'en-tête X-Cache (HIT, MISS, UPDATED ou STALE)
        """
        type_mime = mimetypes.guess_type(content_name)[0] or "application/octet-stream"
        self._send_content(type_mime, contenu, {"X-Cache": etat})

    def fetch_from_origin(self, nom):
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
