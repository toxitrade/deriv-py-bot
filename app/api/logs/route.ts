import { NextResponse } from 'next/server';

const RENDER_API = 'https://deriv-py-bot.onrender.com';

export async function GET() {
  try {
    const res = await fetch(`${RENDER_API}/logs?lines=200`, {
      cache: 'no-store',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      return NextResponse.json({ error: `Render responded ${res.status}` }, { status: 502 });
    }
    const data = await res.json();
    const rawLogs: string[] = Array.isArray(data.logs) ? data.logs : (typeof data.logs === 'string' ? data.logs.split('\n').filter(Boolean) : []);
    return NextResponse.json({ logs: rawLogs, count: rawLogs.length, source: 'render' });
  } catch (error: any) {
    return NextResponse.json({ error: error.message, logs: [], count: 0 }, { status: 502 });
  }
}

export async function POST(req: Request) {
  // No se usa: el bot ahora escribe logs localmente y Render expone /logs
  return NextResponse.json({ success: true, count: 0, message: 'POST no necesario, usar GET de Render' });
}