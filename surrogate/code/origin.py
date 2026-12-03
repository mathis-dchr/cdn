"""
Handler du server origin
TODO:
- Créer un nom/identifiant au lieu de le laisser au user
"""

import os, hashlib
import mimetypes
from urllib.parse import unquote, quote # Gére rles caractères spéciaux au format URL

from common import BaseHandler

FILES_DIR = os.environ.get("FILES_DIR", "/files")

class OriginHandler(BaseHandler):
    def do_PUT(self):
        """
        AJOUT : crée un nouveau fichier (201 Created)
        Si le nom existe déjà -> 409, il faut changer de nom ou utiliser POST pour màj le fichier du même nom existant 
        """
        res = self.read_upload()
        if res is None: # Si read_upload renvoie None, erreur déjà partie (405 ou 400) donc stop
            return

        # Récupérer chemin + contenu
        chemin, contenu = res
        if os.path.isfile(chemin): # Si fichier déjà existant : 409 Conflict avec message custom d'indication (pas remplacer un fichier via un ajout)
            return self.send_error(409, "Ce nom existe deja : changer de nom, ou utiliser POST pour mettre a jour")
        self.write_upload(chemin, contenu, 201) # Sinon, écrire + répondre 201 Created

    def do_POST(self):
        """
        MISE A JOUR : remplace le contenu d'un fichier existant (200 Ok)
        Si le nom n'existe pas -> 404, il faut d'abord l'ajouter avec PUT
        """
        res = self.read_upload()
        if res is None:
            return
        
        chemin, contenu = res
        if not os.path.isfile(chemin): # Si fichier pas déjà existant, erreur 404 + message, pas mettre à jour ce qui n'existe pas
            return self.send_error(404, "Ce nom n'existe pas : l'ajouter d'abord avec PUT")
        self.write_upload(chemin, contenu, 200) # Sinon, écrire + répondre 200 OK
    
    def do_GET(self):
        """
        Envoie le contenu demandé à l'utilisateur si trouvé
        """

        # Nom demandé, sans le "/" initial ni les ?query, et sans possibilité de sortir du dossier avec ../
        nom = unquote(self.path.split("?")[0]).lstrip("/")
        racine = os.path.abspath(FILES_DIR)
        chemin = os.path.abspath(os.path.join(racine, nom))
        if not chemin.startswith(racine + os.sep) or not os.path.isfile(chemin):
            return self.send_error(404)

        with open(chemin, "rb") as f:
            contenu = f.read()

        tag = hashlib.sha256(contenu).hexdigest()
        # Validation : si le demandeur a déjà cette version -> 304 sans corps
        tag_client = self.headers.get("If-None-Match", "").strip().strip('"')
        if tag_client == tag:
            self.send_response(304)
            self.send_header("ETag", f'"{tag}"')
            self.end_headers()
            return
        
        type_mime = mimetypes.guess_type(chemin)[0] or "application/octet-stream"

        # TODO: A faire passer en fonction (mais attention ETag)
        self.send_response(200)
        self.send_header("Content-Type", type_mime)
        self.send_header("Content-Length", str(len(contenu)))
        self.send_header("ETag", f'"{tag}"')
        self.end_headers()
        self.wfile.write(contenu)

    def read_upload(self):
        """
        Logique commune à PUT (ajout) et POST (mise à jour) : permet de vérifier le rôle, nettoyer le nom et lire le contenu
        Renvoie (chemin, contenu), ou None si une erreur a déjà été envoyée
        """
        # Nettoyage du nom comme dans serve_origin + pas de sous-dossiers
        nom = unquote(self.path.split("?")[0]).lstrip("/")
        racine = os.path.abspath(FILES_DIR) # Chemin complet du dossier d'origine,abspath pour résoudre les ..
        chemin = os.path.abspath(os.path.join(racine, nom)) # Chemin complet du fichier visé
        if nom == "" or "/" in nom or not chemin.startswith(racine + os.sep):
            # Cas refusés : 
            # - nom = "" si PUT sur / sans nom de fichier
            # - "/" in nom si sous-dossier (par ex a/b.txt), non géré pour l'instant, todo check si besoin
            # - "not chemin startswith(...)" si chemin final qui sort de l'origin, par ex tenter un ../../ pour protéger lors de l'écriture
            self.send_error(400) 
            return None

        # Lire exactement content-length octets, taille du corps du contenu envoyé quele client indique dans l'en-tête
        taille = int(self.headers.get("Content-Length", 0))
        contenu = self.rfile.read(taille) # self.rfile = flux des octets reçus, on en lit taille pour pas bloquer read() en attente
        return chemin, contenu

    def write_upload(self, chemin, contenu, code):
        """
        Reçoit où écrire, quoi écrire, et le code de réponse à envoyer (201 ou 200)
        """
        # Ecrire dans un .tmp puis remplacer pour qu'un GET en parallèle ne voit jamais un fichier à moitié écrit
        tmp = chemin + ".tmp"
        with open(tmp, "wb") as f:
            f.write(contenu)
        os.replace(tmp, chemin) # Pour renomer en supprimant le ".tmp" d'un coup une fois le fichier tout écrit

        tag = hashlib.sha256(contenu).hexdigest() # Calcule nouveau Etag, todo check le nom lors du merge

        self.send_response(code) # Status 201 ou 200
        self.send_header("ETag", f'"{tag}"')
        self.send_header("Content-Length", "0") # Pas de corps dans la réponse pour pas que le client attende
        self.end_headers()
