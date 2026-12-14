import os
import subprocess
from urllib.parse import quote
import urllib.request # Pour faire une requête HTTP (surrogate devient un client de l'origin)
import urllib.error # Pour catch les error, origin éteint, 404..

# Nécessite l'installation d'arp-scan dans l'image des serveurs

CLUSTER_IFACE = os.environ.get("CLUSTER_IFACE", "eth1")


def lister_surrogate():
    """
    Retourne les addresses de tous les surrogates du cluster
    """
    return subprocess.run(["arp-scan", "-I", CLUSTER_IFACE, "-l", "-x", "-q"], capture_output=True, text=True).stdout.split()[0::2]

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
