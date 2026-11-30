import os

from core.api import build_app
from waitress import serve

app = build_app()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', '8000'))
    print(f'\n[DAU VET] Ung dung: http://127.0.0.1:{port}', flush=True)
    try:
        serve(app, host='127.0.0.1', port=port, threads=4,
              max_request_body_size=22 * 1024 * 1024, channel_timeout=120)
    finally:
        app.extensions['dauvet_jobs'].shutdown()
        app.extensions['dauvet_quality'].shutdown()
