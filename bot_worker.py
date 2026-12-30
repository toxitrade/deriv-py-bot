#!/usr/bin/env python3
"""
Bot worker - corre como proceso separado en Render background worker
"""
import os
import sys
import asyncio
import time
import json

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bot_python.binary import HMAFlowBot, state as binary_state
from bot_python.multiplier_bot_1 import MultiplierBot, state as multiplier_state, CONFIG

CONFIG_FILE = "config.json"

def _load_config():
    """Carga config desde config.json + variables de entorno."""
    cfg = dict(CONFIG)
    # Override from config.json if exists
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                file_cfg = json.load(f)
            cfg.update(file_cfg)
        except:
            pass

    return cfg

async def run_bot():
    """Ejecuta el bot en loop persistente."""
    cfg = _load_config()
    mode = cfg.get("mode", "binary").lower()

    if mode == "multiplier":
        bot = MultiplierBot(cfg)
        state = multiplier_state
    else:
        bot = HMAFlowBot(cfg)
        state = binary_state

    print(f"[WORKER] Iniciando bot en modo {mode}...")

    while True:
        try:
            await bot.run()
        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"[WORKER] Error en bot: {e}. Reiniciando en 5s...")
            await asyncio.sleep(5)

if __name__ == "__main__":
    asyncio.run(run_bot())
