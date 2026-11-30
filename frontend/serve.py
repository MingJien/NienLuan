"""Zero-dependency local frontend server. Opens the browser after binding port 5173."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import webbrowser


class NoCacheHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()


if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    handler = partial(NoCacheHandler, directory=str(root))
    try:
        with ThreadingHTTPServer(('127.0.0.1', 5173), handler) as server:
            print('\n[DAU VET] Frontend: http://127.0.0.1:5173')
            print('[DAU VET] Nhan Ctrl+C de dung. / Press Ctrl+C to stop.')
            try:
                webbrowser.open('http://127.0.0.1:5173', new=2)
            except Exception:
                pass
            server.serve_forever()
    except OSError as e:
        print(f'[DAU VET] Khong the khoi dong frontend (port 5173 dang duoc su dung?): {e}')
        raise SystemExit(1)
    except KeyboardInterrupt:
        print('\n[DAU VET] Frontend stopped.')
