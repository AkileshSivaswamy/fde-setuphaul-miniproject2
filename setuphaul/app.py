"""Run with python3 app.py. Binds to loopback by default."""
from argparse import ArgumentParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

from dispatch import Dispatch, InputError, ROOT


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / 'web'), **kwargs)

    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if urlsplit(self.path).path == '/api/board':
            self.send_json(200, self.server.dispatch.board())
        else:
            super().do_GET()

    def do_POST(self):
        action = urlsplit(self.path).path.removeprefix('/api/')
        if action not in ('chat', 'request', 'process', 'refresh', 'cancel', 'acknowledge', 'deliver'):
            return self.send_json(404, {'message': 'Unknown action.'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 1 <= size <= 8192:
                raise InputError('Send a JSON object of at most 8 KB.')
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise InputError('Send a JSON object.')
            for field in ('key', 'text', 'driver', 'shipment'):
                if field in payload and not isinstance(payload[field], str):
                    raise InputError(f'{field} must be text.')
            if 'offer' in payload and type(payload['offer']) is not int:
                raise InputError('Offer ID must be a number.')
            self.send_json(200, self.server.dispatch.command(action, payload))
        except (ValueError, UnicodeError) as error:
            self.send_json(400, {'message': str(error)})
        except sqlite3.OperationalError as error:
            if 'locked' not in str(error):
                raise
            self.send_json(503, {'message': 'Database busy. Retry with the same message key.'})


def main():
    parser = ArgumentParser()
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--db', type=Path, default=ROOT / 'run' / 'dispatch.sqlite')
    args = parser.parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    dispatch = Dispatch(args.db)
    if not args.db.exists():
        dispatch.create()
    with ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as server:
        server.dispatch = dispatch
        print(f'SetuHaul Dispatch on http://127.0.0.1:{server.server_port}', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
