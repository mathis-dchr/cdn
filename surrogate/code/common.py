"""
Fonctions communes aux handlers du surrogate et de l'origin
"""

from http.server import  SimpleHTTPRequestHandler


class BaseHandler(SimpleHTTPRequestHandler):
    def do_HEAD(self):
        """
        Refuse HEAD : sinon SimpleHTTPRequestHandler sert les fichiers du dossier /code
        """
        self.send_error(405)

    def _send_content(self, type_mime, content, headers=None):
        """
        Renvoie le contenu à l'utilisateur

        Parameters:
            type_mime: type du contenu envoyé à l'utilisateur
            content: Contenu qui va être envoyé à l'utilsateur
            headers: en-têtes supplémentaires (dictionnaire), facultatif
        """
        self.send_response(200)
        self.send_header("Content-Type", type_mime)
        self.send_header("Content-Length", str(len(content)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(content)

    def send_error(self, code, message=None, explain=None):
        """
        Envoie une image d'erreur
        """
        if code == 404:
            try:
                with open("404PasImage.png", "rb") as f:  # relatif au WORKDIR /code de l'image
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
