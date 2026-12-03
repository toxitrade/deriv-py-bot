# Árbol de procesos del bot — Deriv (Render)

## Árbol de procesos en Render

```
Render (web service — uvicorn main:app)
└── FastAPI app (PID 1 del contenedor)
    ├── lifespan: inicia HMAFlowBot (binary) y MultiplierBot en background
    │   └── bot.run()  (asyncio event loop, hilo único)
    │       ├── connect_public()
    │       │   └── wss://api.derivws.com/trading/v1/options/ws/public  (ticks 1HZ50V)
    │       ├── connect_trading()
    │       │   └── wss://otp.binaryws.com/websockets/v3  (compra/venta contratos, autenticado con DERIV_TOKEN)
    │       └── on_candle() cada vela 1m
    │           ├── calcula HMA + Flow (Mladen)
    │           ├── si hay posición abierta y completó 1 min: _close_contract() → sell_contract (cierre activo)
    │           ├── si no hay posición y hay señal: buy_contract → TradeRecord en state.trades (abierto)
    │           └── update_trades_from_profit_table() → asigna pnl/win reales desde Deriv
    ├── FastAPI routes (HTTP)
    │   ├── GET  /          → dashboard HTML embebido
    │   ├── GET  /status    → state.trades, balance, daily_pnl, martingale_step, position
    │   ├── GET  /signals   → última señal
    │   ├── GET  /health    → health check Render
    │   ├── POST /start     → inicia bot si no está corriendo
    │   └── POST /stop      → detiene bot
    └── workers: solo asyncio event loop (no hay procesos hijos adicionales)
```

## Lógica en Render

1. **Iniciar bot** (`POST /start`): crea `HMAFlowBot`, conecta WS público (ticks) y WS de trading (contratos), carga velas históricas 1m, entra al loop `run()`.
2. **Cada vela 1m** (`on_candle`): calcula HMA y Flow. Si hay señal de cruce y no hay posición abierta, compra contrato binary CALL/PUT de 1 min en Deriv y registra `TradeRecord` en `state.trades` (pnl=None, win=None → abierto).
3. **Salida**: al completar 1 min desde la entrada, vende el contrato con `sell_contract` (cierre activo). Espera 3s, obtiene balance y sincroniza `profit_table` de Deriv para asignar `pnl` y `win` reales al `TradeRecord`.
4. **Estado expuesto**: `GET /status` devuelve balance, daily_pnl, trades_today, martingale_step, position y lista de trades con entry/exit/stake/pnl/win.
5. **PnL de sesión**: `daily_pnl = balance_actual − session_start_balance`.

## Conexiones con Vercel

| Origen → Destino | Qué se envía | Para qué |
|---|---|---|
| **Render bot** → **Vercel** `POST /api/trades` | Cada trade cerrado (id, symbol, side, entry, exit, stake, pnl, win, trade_id) | Persistir trades en Vercel Blob (`trades.json`) para que el dashboard de Vercel los muestre sin consultar Render constantemente |
| **Vercel frontend** → **Render** `GET /status`, `GET /signals` | Consultar estado en tiempo real del bot | Leer balance, PnL, trades, señal desde Render |
| **Vercel** → **Vercel Blob** | Leer/escribir `trades.json` | Almacenamiento de las últimas 50 trades (capped) |

Flujo: el bot en Render coloca y cierra operaciones en Deriv, envía cada trade cerrado a Vercel (`/api/trades`), y el dashboard de Vercel lee de su propio Blob (rápido) o de Render `/status` (tiempo real).
