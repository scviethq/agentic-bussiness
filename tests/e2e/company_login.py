"""Trang đăng nhập giả của công ty: máy chủ OpenID Connect nhỏ, chạy trên máy này, chữ ký thật."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

CLIENT, SECRET = "ung-dung", "khoa-cong-ty"


class CompanyLogin:
    def __init__(self, email: str):
        self.email, self.key, self.codes = email, rsa.generate_private_key(public_exponent=65537, key_size=2048), {}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def say(self, body, kind="application/json"):
                raw = (body if isinstance(body, str) else json.dumps(body)).encode()
                self.send_response(200)
                self.send_header("content-type", f"{kind}; charset=utf-8")
                self.send_header("content-length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                parts = urlsplit(self.path)
                if parts.path == "/.well-known/openid-configuration":
                    return self.say({"issuer": outer.issuer, "authorization_endpoint": f"http://localhost:{outer.port}/vao", "token_endpoint": f"{outer.issuer}/token",
                                     "jwks_uri": f"{outer.issuer}/keys", "token_endpoint_auth_methods_supported": ["client_secret_post"]})
                if parts.path == "/keys":
                    return self.say({"keys": [{**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(outer.key.public_key())), "kid": "k", "use": "sig"}]})
                asked = {k: v[0] for k, v in parse_qs(parts.query).items()}
                code = f"ma-{len(outer.codes)}"
                outer.codes[code] = asked
                back = f"{asked['redirect_uri']}?{urlencode({'code': code, 'state': asked['state']})}"
                self.say(f"<h1>Trang đăng nhập của công ty</h1><a href=\"{back.replace('&', '&amp;')}\">Tôi là {outer.email}</a>", "text/html")

            def do_POST(self):
                sent = {k: v[0] for k, v in parse_qs(self.rfile.read(int(self.headers["content-length"])).decode()).items()}
                asked, now = outer.codes.pop(sent["code"]), int(time.time())
                if (sent["client_id"], sent["client_secret"], sent["redirect_uri"]) != (CLIENT, SECRET, asked["redirect_uri"]):
                    return self.say({"error": "invalid_client"})
                self.say({"id_token": jwt.encode({"iss": outer.issuer, "aud": CLIENT, "sub": f"ma-cua-{outer.email}", "email": outer.email, "iat": now, "exp": now + 60,
                                                  "nonce": asked["nonce"]}, outer.key, "RS256", headers={"kid": "k"})})

        self.server = ThreadingHTTPServer(("0.0.0.0", 0), Handler)
        self.port = self.server.server_port
        self.issuer = f"http://host.docker.internal:{self.port}"  # bản chạy gọi từ trong container; trình duyệt gọi localhost
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
