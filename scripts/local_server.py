"""Servidor local de desarrollo: sirve web/ y enruta /v1/* al handler. Solo biblioteca estándar.

Uso:  python scripts/local_server.py [--port 8080]
La IA está apagada por defecto. Para activar Bedrock más adelante:
      GUARDIAN_AI_MODE=bedrock python scripts/local_server.py   (necesita boto3 y credenciales AWS)
"""

from __future__ import annotations

import argparse
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from guardian.wiring import build_app  # noqa: E402

WEB_DIR = ROOT / "web"
APP = build_app(os.environ)


class LocalHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")  # local dev: never serve stale files
        super().end_headers()

    # ---- API routes -> handler.py (same event shape as API Gateway HTTP) ----

    def _api(self, method: str) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8") if length else ""
        path = self.path.split("?", 1)[0]
        event = {
            "requestContext": {"http": {"method": method, "path": path}},
            "rawPath": path,
            "body": body,
            "isBase64Encoded": False,
        }
        response = APP.handle(event)
        payload = response["body"].encode("utf-8")
        self.send_response(response["statusCode"])
        for name, value in response["headers"].items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _is_api(self) -> bool:
        return self.path.startswith("/v1/")

    def do_GET(self) -> None:
        self._api("GET") if self._is_api() else super().do_GET()

    def do_POST(self) -> None:
        if self._is_api():
            self._api("POST")
        else:
            self.send_error(405)

    def do_OPTIONS(self) -> None:
        self._api("OPTIONS") if self._is_api() else self.send_error(405)


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy Guardian local server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")))
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), LocalHandler)
    mode = os.environ.get("GUARDIAN_AI_MODE", "off")
    print(f"Deploy Guardian local server: http://{args.host}:{args.port}  (AI mode: {mode})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")


if __name__ == "__main__":
    main()
