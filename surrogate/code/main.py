'''
Fichier exécuté dès le lancement du serveur
Permet de choisir le handler selon si le serveur est l'origin, ou un surrogate
'''

import os
from http.server import HTTPServer

from origin import OriginHandler
from surrogate import SurrogateHandler, warm

TYPE = os.environ.get("TYPE", "surrogate")
PORT = int(os.environ.get("PORT", 80))

if TYPE == "origin":
    handler = OriginHandler
elif TYPE == "surrogate":
    handler = SurrogateHandler
    warm()  # Préchauffe avant d'accepter des requêtes
else:
    raise Exception("Type de serveur pas connu")
    
HTTPServer(("0.0.0.0", PORT), handler).serve_forever()