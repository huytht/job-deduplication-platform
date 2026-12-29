"""Bounded public product gateway. Authentication/roles are enforced by FastAPI."""

import http.client
import re
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


READ_PATH = re.compile(
    r"/(?:app|admin|research|static/(?:app\.js|style\.css|(?:product|workflow|dashboard)\.(?:js|css)|favicon\.svg|favicon-32x32\.png|apple-touch-icon\.png|tinix-hero\.svg)|api/(?:overview|runs|stats|companies|"
    r"auto-clusters(?:/[^/]+)?|r-figures/[^/]+\.png|auth/me|search-index|jobs(?:/\d+)?|jobs-filters|jobs-insights|me/overview|"
    r"submission-summary|admin/submission-summary|published-jobs(?:/[^/]+)?|submissions(?:/[^/]+)?|admin/submissions|saved-jobs|admin/users|pairs(?:/[^/]+)?|exports/[a-f0-9]{32}/(?:demo_before_after\.png|before_after\.csv)))?\Z"
)
SAVED_JOB_KEY = r"(?:[0-9]+|published(?::|%3[Aa])[A-Za-z0-9_-]{1,80})"
WRITE_PATHS = {
    'POST': re.compile(r'/api/(?:auth/(?:login|logout|password|register)|submissions(?:/[^/]+/actions)?|admin/users|publish)\Z'),
    'PUT': re.compile(rf'/api/(?:saved-jobs/{SAVED_JOB_KEY}|pairs/[^/]+/decision)\Z'),
    'DELETE': re.compile(rf'/api/saved-jobs/{SAVED_JOB_KEY}\Z'),
    'PATCH': re.compile(r'/api/(?:admin/users/[^/]+|submissions/[^/]+)\Z'),
}


class PublicGateway(BaseHTTPRequestHandler):
    def deny(self):
        self.send_error(403, "Route or method is not published")

    do_OPTIONS = do_TRACE = do_CONNECT = deny

    def do_POST(self):
        self.serve(head=False)

    do_PUT = do_PATCH = do_DELETE = do_POST

    def do_HEAD(self):
        self.serve(head=True)

    def do_GET(self):
        self.serve(head=False)

    def serve(self, head):
        target = urlsplit(self.path)
        allowed = READ_PATH if self.command in ('GET', 'HEAD') else WRITE_PATHS.get(self.command)
        if target.scheme or target.netloc or not allowed or not allowed.fullmatch(target.path):
            self.deny()
            return
        self.connection.settimeout(20)
        try:
            transfer = self.headers.get('Transfer-Encoding', '').lower()
            if transfer:
                if transfer != 'chunked' or self.headers.get('Content-Length') is not None:
                    raise ValueError('Ambiguous request framing')
                pieces, total = [], 0
                for _ in range(1024):
                    line = self.rfile.readline(130)
                    if len(line) > 128 or not line.endswith(b'\r\n'):
                        raise ValueError('Invalid chunk header')
                    size = int(line.strip().split(b';', 1)[0], 16)
                    if size < 0 or total + size > 65536:
                        raise ValueError('Request body too large')
                    if size == 0:
                        # Bound and discard trailers. They are never forwarded.
                        for _ in range(64):
                            trailer = self.rfile.readline(1026)
                            if trailer == b'\r\n':
                                break
                            if len(trailer) > 1024 or not trailer.endswith(b'\r\n'):
                                raise ValueError('Invalid trailer')
                        else:
                            raise ValueError('Too many trailers')
                        break
                    piece = self.rfile.read(size)
                    if len(piece) != size or self.rfile.read(2) != b'\r\n':
                        raise ValueError('Incomplete request body')
                    pieces.append(piece)
                    total += size
                else:
                    raise ValueError('Too many chunks')
                body_in = b''.join(pieces)
            else:
                length = int(self.headers.get('Content-Length', '0'))
                if length < 0 or length > 65536:
                    raise ValueError('Request body too large')
                body_in = self.rfile.read(length) if length else None
                if length and len(body_in) != length:
                    raise ValueError('Incomplete request body')
        except (ValueError, OSError):
            self.send_error(400, 'Invalid or oversized request body')
            return
        forwarded = {name: self.headers[name] for name in ('Content-Type', 'Cookie', 'Origin', 'Host', 'X-CSRF-Token') if name in self.headers}
        # Never pass a caller-supplied trust token. This credential identifies the
        # HTTPS ingress to FastAPI and is independent of end-user authentication.
        token = os.getenv('TINIX_PROXY_TOKEN', '')
        if token:
            forwarded['X-Tinix-Proxy'] = token
            forwarded['X-Forwarded-Proto'] = 'https'
        upstream = http.client.HTTPConnection("web", 8088, timeout=120 if target.path == "/api/publish" else 30)
        try:
            upstream.request('GET' if head else self.command, self.path, body=body_in, headers=forwarded)
            response = upstream.getresponse()
            body = response.read()
            content_type = response.getheader("Content-Type", "application/octet-stream")
            self.send_response(response.status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", "no-store")
            for key, value in response.getheaders():
                if key.lower() in ('set-cookie', 'location', 'x-tinix-cache', 'retry-after'):
                    self.send_header(key, value)
            self.end_headers()
            if not head:
                self.wfile.write(body)
        except (OSError, http.client.HTTPException):
            self.send_error(502, "Dashboard temporarily unavailable")
        finally:
            upstream.close()


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), PublicGateway).serve_forever()
