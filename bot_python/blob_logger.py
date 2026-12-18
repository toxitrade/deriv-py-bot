"""Logging handler que solo registra localmente (sin blob).

El dashboard lee los logs directamente del endpoint /logs de Render.
"""

import logging
import sys
from typing import List, Optional


class LocalLogHandler(logging.Handler):
    """Handler de logging que mantiene las últimas líneas en memoria."""

    def __init__(self, max_lines: int = 200):
        super().__init__()
        self.max_lines = max_lines
        self._lines: List[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
        except Exception:
            msg = record.getMessage()

        line = f"{msg}"
        self._lines.append(line)
        if len(self._lines) > self.max_lines:
            self._lines = self._lines[-self.max_lines:]

    def get_lines(self) -> List[str]:
        return list(self._lines)


# Instancia singleton
_local_handler: Optional[LocalLogHandler] = None


def get_local_handler() -> Optional[LocalLogHandler]:
    return _local_handler


def set_local_handler(handler: LocalLogHandler) -> None:
    global _local_handler
    _local_handler = handler
    print("[LocalLogHandler] Handler registrado como singleton", flush=True)
