# deriv-py-bot

Bot de trading en multipliers de Deriv (frxXAUUSD / Gold-USD) con estrategia HMA + Mladen Flow.

Velas: 1 hora (`granularity: 3600`). Modo: multiplier.

## Estrategia

- **Indicadores**: HMA (period 20) + Mladen Flow (period 14, smooth 3).
- **Señal ORIG**: HMA alcista + flujo positivo → CALL; HMA bajista + flujo negativo → PUT.
- **Filtro**: flujo absoluto >= umbral (`flow_threshold`, default 0.7).
- **Gestión**: TP 0.1%, SL 0.1%, multiplicador x100, stake 10 USD.
- **Mejor backtest (frxXAUUSD 1h, 2000 velas)**: ORIG fa=0.7 cd=5 → 251 trades, WR 57.0%, PnL +35.00 USD.

## Instalación

```bash
pip install -r requirements.txt
pip install -r requirements_web.txt
```

## Ejecutar

```bash
# Modo PAPER (sin operaciones reales)
python3 main.py

# Modo DEMO (con token real de Deriv)
DERIV_TOKEN=tu_token python3 main.py
```

Despliegue en Render: `render.yaml` con `DERIV_BOT_MODE=multiplier`.

## Endpoints FastAPI

- `GET /` — estado del bot
- `GET /health` — health check
- `GET /status` — posición, trades, PnL, multiplicador
- `GET /config` — configuración de multipliers (symbol, stake, multiplicador, modo, TP/SL %, flow umbral)
- `GET /signals` — última señal
- `POST /start` — iniciar bot en background
- `POST /stop` — detener bot
- `GET /docs` — documentación Swagger

## Dashboard (Vercel/Next.js)

`app/dashboard/page.tsx` consume `/status`, `/signals` y `/config` y muestra:
- Estado del bot, símbolo actual, balance, PnL diario, multiplicador.
- Configuración de multipliers: símbolo, stake, multiplicador, modo, TP %, SL %, flow umbral.
- Historial de trades con símbolo, tipo, entrada, salida, stake, PnL y resultado.

## Variables de entorno (`.env`)

| Variable | Default | Descripción |
|---|---|---|
| `DERIV_TOKEN` | — | Token de Deriv (obligatorio para modo real) |
| `DERIV_DEMO` | true | Cuenta demo |
| `DERIV_APP_ID` | 358RYB5DzX4uJoXl82iyk | App ID de Deriv |
| `DERIV_SYMBOL` | frxXAUUSD | Símbolo del multiplier |
| `DERIV_BOT_MODE` | multiplier | Modo de operación |
| `DERIV_HMA_PERIOD` | 20 | Periodo HMA |
| `DERIV_FLOW_THRESHOLD` | 0.7 | Umbral absoluto del flujo |
| `DERIV_MULTIPLIER` | 100 | Multiplicador del contrato |
| `DERIV_TP_PCT` | 0.001 | Take profit (0.1%) |
| `DERIV_SL_PCT` | 0.001 | Stop loss (0.1%) |
| `DERIV_STAKE` | 10.0 | Stake por trade (USD) |

Copia `.env.example` a `.env` y configura `DERIV_TOKEN` con tu token de Deriv.

## Backtest

Scripts en `/home/salmarina/deriv/temp/` para descargar velas de Deriv y evaluar la estrategia en histórico. Resultados guardados en `progress.log`.