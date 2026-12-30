import asyncio, json, websockets, os

PATH = '/home/salmarina/deriv-py-bot/real_1HZ25V.json'
SYMBOL = '1HZ25V'
TARGET = 50000

async def fetch_chunk(symbol, end, retries=3):
    for attempt in range(retries):
        try:
            async with websockets.connect(
                "wss://api.derivws.com/trading/v1/options/ws/public",
                ping_interval=None, close_timeout=30, open_timeout=30
            ) as ws:
                req = {
                    "ticks_history": symbol,
                    "adjust_start_time": 1,
                    "end": end,
                    "start": 1,
                    "style": "ticks",
                    "count": 10000
                }
                await ws.send(json.dumps(req))
                async for raw in ws:
                    msg = json.loads(raw)
                    if msg.get("msg_type") == "history":
                        h = msg.get("history", {})
                        return h.get("prices", []), h.get("times", [])
                    elif msg.get("msg_type") == "error":
                        print("ERR", msg.get("error"))
                        return None, None
                    else:
                        break
        except Exception as e:
            print(f"attempt {attempt+1} err: {e}")
            await asyncio.sleep(2)
    return None, None

async def main():
    # load existing
    existing = []
    if os.path.exists(PATH):
        try:
            existing = json.load(open(PATH))
        except Exception:
            existing = []
    print(f"existing {len(existing)}")
    # We store latest N. To resume, need oldest time. We don't have times, so restart full but skip already? 
    # Simpler: fetch fresh fully with retries.
    all_prices = []
    end = "latest"
    while len(all_prices) < TARGET:
        prices, times = await fetch_chunk(SYMBOL, end)
        if not prices:
            print("no more data / fail")
            break
        all_prices = prices + all_prices
        print(f"  +{len(prices)} total={len(all_prices)}")
        end = times[0] - 1 if times else None
        if end is None:
            break
        await asyncio.sleep(1)
    if len(all_prices) > TARGET:
        all_prices = all_prices[-TARGET:]
    print(f"final: {len(all_prices)}")
    with open(PATH, 'w') as f:
        json.dump(all_prices, f)
    print("saved")

asyncio.run(main())
