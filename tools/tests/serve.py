#!/usr/bin/env python3
"""A local stand-in for Netlify, used by the checks in this folder.

It serves ../../site the way Netlify serves it: pretty URLs (/weddings is weddings.html), a 301 from a trailing slash,
the redirects in netlify.toml with the query string carried over, the 404 page, and a form endpoint (POST /) that
answers 200 and keeps what was posted so a check can read it back.

Run it by hand to look at the site:  python3 tools/tests/serve.py 8770   then open http://127.0.0.1:8770/
"""
import http.server
import mimetypes
import os
import sys
import threading
import tomllib
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SITE = os.path.join(ROOT, 'site')
mimetypes.add_type('image/webp', '.webp')
mimetypes.add_type('font/woff2', '.woff2')


def redirects():
    rules = tomllib.load(open(os.path.join(ROOT, 'netlify.toml'), 'rb'))['redirects']
    return [(r['from'], r['to'], r['status']) for r in rules if r['from'].startswith('/')]


class Handler(http.server.BaseHTTPRequestHandler):
    posts = []          # every POST: {'path', 'fields'}
    gets = []           # every GET path with its query string
    rules = redirects()

    def log_message(self, *a):
        pass

    def _send(self, status, body=b'', ctype='text/html; charset=utf-8', headers=()):
        self.send_response(status)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        if self.command != 'HEAD':
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):   # the browser moved on before the file arrived
                pass

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        Handler.gets.append(self.path)
        q = ('?' + u.query) if u.query else ''
        path = urllib.parse.unquote(u.path)
        bare = path.rstrip('/') or '/'
        for frm, to, status in Handler.rules:
            if bare == frm or (frm.endswith('/*') and bare.startswith(frm[:-1])):
                return self._send(status, headers=[('Location', to + q)])
        if path != '/' and path.endswith('/'):            # Netlify pretty URLs: /about/ -> /about
            return self._send(301, headers=[('Location', bare + q)])
        fs = os.path.normpath(os.path.join(SITE, path.lstrip('/')))
        if not fs.startswith(SITE):
            return self._send(403)
        if os.path.isdir(fs):
            fs = os.path.join(fs, 'index.html')
        elif not os.path.isfile(fs) and os.path.isfile(fs + '.html'):
            fs += '.html'
        if not os.path.isfile(fs):
            return self._send(404, open(os.path.join(SITE, '404.html'), 'rb').read())
        ctype = mimetypes.guess_type(fs)[0] or 'application/octet-stream'
        if ctype.startswith('text/') or ctype in ('application/javascript', 'image/svg+xml'):
            ctype += '; charset=utf-8'
        self._send(200, open(fs, 'rb').read(), ctype)

    do_HEAD = do_GET

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode('utf-8', 'replace')
        Handler.posts.append({'path': self.path, 'fields': dict(urllib.parse.parse_qsl(body, keep_blank_values=True))})
        self._send(200, b'ok', 'text/plain')


def start(port=0):
    """Start the server on a free port in a background thread; returns (server, port)."""
    Handler.posts, Handler.gets, Handler.rules = [], [], redirects()
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


if __name__ == '__main__':
    srv, port = start(int(sys.argv[1]) if len(sys.argv) > 1 else 8770)
    print('serving %s at http://127.0.0.1:%d/' % (SITE, port))
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
