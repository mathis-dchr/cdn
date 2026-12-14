import os
import subprocess
import time
from urllib.parse import quote
import urllib.request # Pour faire une requête HTTP (surrogate devient un client de l'origin)
import urllib.error # Pour catch les error, origin éteint, 404..

# Nécessite l'installation d'arp-scan dans l'image des serveurs

CLUSTER_IFACE = os.environ.get("CLUSTER_IFACE", "eth1")
# Un scan prend 1 à 2 s : la liste des voisins est réutilisée pendant ce délai (secondes).
SCAN_TTL = int(os.environ.get("CLUSTER_SCAN_TTL", 60))

peers = []
last_scan = 0.0


def lister_surrogate():
    """
    Retourne les adresses de tous les surrogates du cluster, avec un scan au plus tous les SCAN_TTL secondes
    """
    global peers, last_scan
    if time.monotonic() - last_scan > SCAN_TTL:
        result = subprocess.run(["arp-scan", "-I", CLUSTER_IFACE, "-l", "-x", "-q"], capture_output=True, text=True)
        found = result.stdout.split()[0::2]
        # Une liste vide n'est pas gardée : le réseau n'est peut-être pas encore configuré.
        if found:
            peers = found
            last_scan = time.monotonic()
    return peers

def ask_surrogate(address, content_name):
    """
    Demande le contenu à un surrogate du cluster à l'adresse {address}

    Parameters:
        address: adresse du surrogate à interroger
        content_name: nom du contenu demandé

    Return:
        Si le surrogate a le contenu : (contenu, tag)
        Sinon : (None, None)
    """
    try:
        with urllib.request.urlopen(f"http://{address}/cluster/{quote(content_name)}", timeout=10) as rep:
            contenu = rep.read()
            tag = rep.headers.get("ETag", "").strip('"')
            return contenu, tag
    except (urllib.error.URLError, OSError):
        return None, None
