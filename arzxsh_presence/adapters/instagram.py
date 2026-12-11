from __future__ import annotations

import os
import time

from .base import Adapter

NOTE_LIMIT = 60
DEFAULT_MIN_INTERVAL = 180


def format_note(title, artist):
    text = f"\U0001f3a7 {title} - {artist}" if artist else f"\U0001f3a7 {title}"
    if len(text) <= NOTE_LIMIT:
        return text
    return text[: NOTE_LIMIT - 1].rstrip() + "\u2026"


class InstagramAdapter(Adapter):
    name = "instagram"

    def __init__(self, session_file=None, dry_run=True, min_interval=DEFAULT_MIN_INTERVAL, clock=time.time):
        self.session_file = session_file or os.environ.get("ARZXSH_IG_SESSION_FILE", "")
        self.dry_run = dry_run
        self.min_interval = max(60, int(min_interval))
        self.clock = clock
        self.enabled = bool(self.session_file) or dry_run
        self._last_posted_at = 0.0
        self._last_track_key = None
        self._client = None

    def _load_client(self):
        if self._client is not None:
            return self._client
        from instagrapi import Client

        client = Client()
        client.load_settings(self.session_file)
        self._client = client
        return client

    def handle(self, event):
        if event.type != "playing":
            return "ignored"
        if event.track_key == self._last_track_key:
            return "duplicate"
        now = self.clock()
        if now - self._last_posted_at < self.min_interval:
            return "rate limited"
        note = format_note(event.title, event.artist)
        if self.dry_run:
            self._last_posted_at = now
            self._last_track_key = event.track_key
            return f"dry-run: would post note {note!r}"
        if not self.session_file:
            return "no session file configured"
        try:
            client = self._load_client()
            client.create_note(note)
        except Exception as exc:
            return f"instagram error: {type(exc).__name__}"
        self._last_posted_at = now
        self._last_track_key = event.track_key
        return "ok"
