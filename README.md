# deriv-py-bot

Bot de trading HMA + Mladen Flow con API FastAPI.

## Instalación

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Ejecutar FastAPI

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

O directamente:

```bash
python3 main.py
```

## Endpoints

- `GET /` — estado básico
- `GET /health` — health check
- `GET /status` — estado detallado del bot
- `GET /config` — configuración actual
- `POST /config` — actualizar configuración
- `POST /start` — iniciar el bot
- `POST /stop` — detener el bot
- `GET /signals` — última señal
- `GET /logs?lines=50` — últimas líneas del log
- `GET /docs` — documentación Swagger

## Variables de entorno

Copia `.env.example` a `.env` y configura `DERIV_TOKEN`, `DERIV_ACCOUNT_ID` y `DERIV_APP_ID`.

Para despliegues, Render puede usar `render.yaml`, con:

```bash
uvicorn main:app --host 0.0.0.0 --port $PORT
```
