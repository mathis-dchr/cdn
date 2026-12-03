import os
from http.server import  SimpleHTTPRequestHandler

TYPE = os.environ.get("TYPE", "surrogate")
PORT = int(os.environ.get("PORT", 80))
DOSSIER = os.path.dirname(os.path.abspath(__file__))

class BaseHandler(SimpleHTTPRequestHandler):
    def _send_content(self, type_mime, content):
            """
            Renvoie le contenu à l'utilisateur
            
            Parameters:
                type_mime: type du contenu envoyé à l'utilisateur
                content: Contenu qui va être envoyé à l'utilsateur
            """
            self.send_response(200)
            self.send_header("Content-Type", type_mime)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

    
    def send_error(self, code, message=None, explain=None):
        """
        Envoie une image d'erreur
        """
        if code == 404:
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
