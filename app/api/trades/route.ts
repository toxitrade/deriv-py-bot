import { NextResponse } from 'next/server';

// Proxy a Render /status para obtener trades con estado persistente
const RENDER_URL = "https://deriv-py-bot.onrender.com";

export async function GET() {
  try {
    const res = await fetch(`${RENDER_URL}/status`, {
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
    });
    if (!res.ok) {
      return NextResponse.json({ trades: [], count: 0, error: `Render ${res.status}` });
    }
    const data = await res.json();
    const trades = Array.isArray(data.trades) ? data.trades : [];
    return NextResponse.json({ trades, count: trades.length, source: "render" });
  } catch (error: any) {
    return NextResponse.json({ trades: [], count: 0, error: error.message }, { status: 500 });
  }
}

export async function POST(req: Request) {
  try {
    const newTrade = await req.json();
    await fetch(`${RENDER_URL}/trades`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(newTrade),
    });
    return NextResponse.json({ success: true });
  } catch (error: any) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }
}

export async function DELETE() {
  try {
    await fetch(`${RENDER_URL}/trades`, { method: "DELETE" });
    return NextResponse.json({ success: true, count: 0 });
  } catch (error: any) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }
}
