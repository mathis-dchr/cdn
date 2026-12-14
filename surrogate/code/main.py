'''
Fichier exécuté dès le lancement du serveur
Permet de choisir le handler selon si le serveur est l'origin, ou un surrogate
'''

import os
from http.server import HTTPServer

TYPE = os.environ.get("TYPE", "surrogate")
PORT = int(os.environ.get("PORT", 80))

# Import selon le rôle : importer surrogate crée un cache sur le disque, inutile sur l'origin.
if TYPE == "origin":
    from origin import OriginHandler as handler
elif TYPE == "surrogate":
    from surrogate import SurrogateHandler as handler
else:
    raise Exception("Type de serveur pas connu")

HTTPServer(("0.0.0.0", PORT), handler).serve_forever()
