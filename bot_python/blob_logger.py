"""Logging handler que sube cada línea al blob de Vercel (bot-logs.json).

Permite que el bot en Render persista logs en el blob de Vercel para que el
dashboard (Next.js en Vercel) pueda leerlos vía /api/logs.
"""

import json
import logging
import sys
import threading
import urllib.request
import urllib.error
from typing import List, Optional


class BlobLogHandler(logging.Handler):
    """Handler de logging que escribe cada entrada al blob de Vercel."""

    def __init__(
        self,
        blob_token: str,
        blob_filename: str = "bot-logs.json",
        max_lines: int = 200,
    ):
        super().__init__()
        self.blob_token = blob_token
        self.blob_filename = blob_filename
        self.max_lines = max_lines
        self._lines: List[str] = []
        self._lock = threading.Lock()
        self._url = f"https://blob.vercel-storage.com/{blob_filename}"
        print(f"[BlobLogHandler] Inicializado con archivo={blob_filename}", flush=True)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
        except Exception:
            msg = record.getMessage()

        line = f"{msg}"
        with self._lock:
            self._lines.append(line)
            if len(self._lines) > self.max_lines:
                self._lines = self._lines[-self.max_lines:]
            snapshot = list(self._lines)

        self._upload(snapshot)

    def _upload(self, lines: List[str]) -> None:
        if not self.blob_token:
            print("[BlobLogHandler] blob_token vacío, no se sube al blob", flush=True)
            return
        payload = json.dumps({"logs": lines, "count": len(lines)}).encode("utf-8")
        req = urllib.request.Request(
            self._url,
            data=payload,
            method="PUT",
            headers={
                "Authorization": f"Bearer {self.blob_token}",
                "Content-Type": "application/json",
                "x-blob-content-type": "application/json",
                "x-blob-cache-control": "3600",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                body = resp.read().decode("utf-8", errors="replace")[:200]
                print(
                    f"[BlobLogHandler] Subidos {len(lines)} logs al blob (HTTP {resp.status}): {body}",
                    flush=True,
                )
        except urllib.error.HTTPError as exc:
            try:
                err_body = exc.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                err_body = "<no body>"
            print(
                f"[BlobLogHandler] ERROR HTTP {exc.code} subiendo logs al blob: {err_body}",
                flush=True,
            )
        except Exception as exc:
            print(f"[BlobLogHandler] ERROR subiendo logs al blob: {exc}", flush=True)

    def get_lines(self) -> List[str]:
        with self._lock:
            return list(self._lines)


# Instancia singleton para reutilizar en múltiples módulos si fuera necesario
_blob_handler: Optional[BlobLogHandler] = None


def get_blob_handler() -> Optional[BlobLogHandler]:
    return _blob_handler


def set_blob_handler(handler: BlobLogHandler) -> None:
    global _blob_handler
    _blob_handler = handler
    print("[BlobLogHandler] Handler registrado como singleton", flush=True)
