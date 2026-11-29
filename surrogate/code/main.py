'''
Lancer le script avec python mickey.py
-> Sur autre terminal, tester avec curl http://localhost/hello ou http://localhost/nom_du_fichier.html --> 200 ok
-> Tester avec curl http://localhost/nom_du_fichier_inexistant.html ou http://localhost/autretexte --> 404 not found

Curl avec Hello renvoie le nom de la machine et l'ip du serveur et du client
Curl avec un fichier existant renvoie le contenu du fichier

'''
import os, socket, hashlib
import mimetypes
from http.server import HTTPServer, SimpleHTTPRequestHandler
from cache import Cache
from urllib.parse import unquote, quote # Gére rles caractères spéciaux au format URL
import urllib.request # Pour faire une requête HTTP (surrogate devient un client de l'origin)
import urllib.error # Pour catch les error, origin éteint, 404..

TYPE = os.environ.get("TYPE", "surrogate")
PORT = int(os.environ.get("PORT", 80))
FILES_DIR = os.environ.get("FILES_DIR", "/files")

# Adresse de l'origin, pour que le surrogate sache à qui demander les fichiers qu'il n'a pas
# En local sur le PC, phase de test, localhost:8000. Dans containerlab : http://20.40.1.2 ? Todo, check
ORIGIN_URL = os.environ.get("ORIGIN_URL", "http://localhost:8000")

# L'origin n'a pas de cache, il sert directement son dossier de fichiers
cache = Cache() if TYPE == "surrogate" else None

DOSSIER = os.path.dirname(os.path.abspath(__file__))

class H(SimpleHTTPRequestHandler):
    """
    Gère les requête HTTP vers le surrogate
    """
    def fetch_from_origin(self, nom):
        """
        Demande le fichier à l'origin
        Renvoie (contenu, tag) si l'origin l'a, ou (None, None) sinon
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

    def serve_origin(self):
        """
        Comportement de l'origin : sert un fichier de FILES_DIR avec son ETag (sha256), ou 404 simple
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
        type_mime = mimetypes.guess_type(chemin)[0] or "application/octet-stream"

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
        # Il n'y a que l'Origin qui peut accepter du contenu, le surrogate refuse (erreur 405 sinon)
        if TYPE != "origin":
            self.send_error(405)
            return None # Pour indiquer la fin de la réponse (l'error) à PUT ou POST qui ont appelé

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
        if TYPE == "origin" and self.path != "/hello": # Garder /hello dispo sur l'origin pour check qu'il tourne. Le surrogate passe à côté de ce if
            return self.serve_origin() # Le reste va à serve_origin, la route /add de test n'existe plus côté origin
    
        if self.path == "/hello": # Si chemin demandé = hello, renvoie ce qui suit, du contenu fabriqué et non pas le contenu d'un fichier
            msg = (f"Hello world from {socket.gethostname()} "
                   f"(ip serveur {self.connection.getsockname()[0]}, "
                   f"client {self.client_address[0]})\n").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)
        # Teste l'ajout de fichier à refaire par la suite
        elif self.path == "/add":
            # Ajoute le fichier test_del.png pour tester la fonction add et delete de cache.py
            with open(os.path.join(DOSSIER, "test_del.png"), "rb") as f:
                contenu = f.read()
            cache.add("test_del.jpg", 250 * 1024 * 1024, "tagtest", contenu)   # taille truquée : 100 Mo
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ajoute\n")
        else:
            # Nom du fichier, sans le "/" initial, sans les ?options et décodé
            nom = unquote(self.path.split("?")[0]).lstrip("/")

            # On ne gère que des fichiers à plat, pas de sous-dossiers pour l'instant, todo après
            if nom == "" or "/" in nom:
                return self.send_error(404)

            etat = "HIT" # On suppose qu'on l'a déjà
            contenu = cache.get(nom)

            if contenu is None: # Si on ne l'a pas --> MISS
                etat = "MISS"
                contenu, tag = self.fetch_from_origin(nom)
                if contenu is None: # L'origin non plus, ou il est éteint -> 404
                    return self.send_error(404)
                # Rangé dans le cache pour la prochaine fois
                cache.add(nom, len(contenu), tag, contenu)

            # On renvoie le contenu au client, avec un header qui dit HIT ou MISS
            type_mime = mimetypes.guess_type(nom)[0] or "application/octet-stream" # Trouve le type tout seul
            self.send_response(200)
            self.send_header("Content-Type", type_mime)
            self.send_header("Content-Length", str(len(contenu)))
            self.send_header("X-Cache", etat)
            self.end_headers()
            self.wfile.write(contenu) # Renvoie le contenu au user


    def send_error(self, code, message=None, explain=None):
        """
        Envoie une image d'erreur
        """
        if code == 404 and TYPE == "surrogate" : # Origin renvoie 404 classique, seul le surrogate renvoie l'image d'erreur
            try:
                with open("404PasImage.png", "rb") as f:  # relatif à www grâce au os.chdir
                    data = f.read()
            except OSError:
                return super().send_error(code, message, explain)  # image absente : 404 classique
            self.send_response(404)  # on garde bien le code 404
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)
        else:
            super().send_error(code, message, explain)

HTTPServer(("0.0.0.0", PORT), H).serve_forever()