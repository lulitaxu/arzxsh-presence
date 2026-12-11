from __future__ import annotations

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .adapters.discord import DiscordAdapter
from .adapters.instagram import InstagramAdapter
from .adapters.lastfm import LastFmAdapter
from .events import EventError, NowPlayingEvent

MAX_BODY = 16384


def default_adapters():
    return [
        DiscordAdapter(os.environ.get("DISCORD_CLIENT_ID", "")),
        InstagramAdapter(
            dry_run=os.environ.get("ARZXSH_IG_DRY_RUN", "1") != "0",
            min_interval=int(os.environ.get("ARZXSH_IG_MIN_INTERVAL", "180")),
        ),
        LastFmAdapter(),
    ]


def make_handler(adapters, token=""):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _reply(self, status, payload):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                self._reply(200, {
                    "ok": True,
                    "adapters": {a.name: a.enabled for a in adapters},
                    "disabled_reasons": {
                        a.name: a.disabled_reason for a in adapters if not a.enabled and a.disabled_reason
                    },
                })
            else:
                self._reply(404, {"ok": False, "error": "not found"})

        def do_POST(self):
            if self.path != "/now-playing":
                self._reply(404, {"ok": False, "error": "not found"})
                return
            if token and self.headers.get("X-Presence-Token", "") != token:
                self._reply(401, {"ok": False, "error": "unauthorized"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY:
                self._reply(413, {"ok": False, "error": "bad body size"})
                return
            try:
                data = json.loads(self.rfile.read(length).decode("utf-8"))
                event = NowPlayingEvent.from_dict(data)
            except (ValueError, UnicodeDecodeError, EventError) as exc:
                self._reply(400, {"ok": False, "error": str(exc)})
                return
            results = {}
            for adapter in adapters:
                try:
                    results[adapter.name] = adapter.handle(event)
                except Exception as exc:
                    results[adapter.name] = f"error: {type(exc).__name__}"
            self._reply(200, {"ok": True, "results": results})

    return Handler


def main():
    host = os.environ.get("ARZXSH_PRESENCE_HOST", "127.0.0.1")
    port = int(os.environ.get("ARZXSH_PRESENCE_PORT", "8799"))
    token = os.environ.get("ARZXSH_PRESENCE_TOKEN", "")
    if host not in ("127.0.0.1", "localhost", "::1") and not token:
        raise SystemExit("refusing non-localhost bind without ARZXSH_PRESENCE_TOKEN")
    adapters = default_adapters()
    server = ThreadingHTTPServer((host, port), make_handler(adapters, token))
    stop_flush = threading.Event()

    def flush_loop():
        while not stop_flush.wait(2):
            for adapter in adapters:
                try:
                    result = adapter.flush()
                except Exception:
                    result = None
                if result:
                    print(f"  {adapter.name}: {result}", flush=True)

    threading.Thread(target=flush_loop, daemon=True).start()
    print(f"arzxsh-presence listening on http://{host}:{port}")
    for adapter in adapters:
        state = "enabled" if adapter.enabled else f"disabled ({adapter.disabled_reason})"
        print(f"  {adapter.name}: {state}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_flush.set()
        for adapter in adapters:
            adapter.close()
        server.server_close()


if __name__ == "__main__":
    main()
