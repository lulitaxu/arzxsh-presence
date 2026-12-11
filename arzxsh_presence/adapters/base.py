from __future__ import annotations


class Adapter:
    name = "base"
    enabled = False

    def handle(self, event):
        raise NotImplementedError

    def close(self):
        pass
