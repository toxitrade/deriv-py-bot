import { NextResponse } from 'next/server';

const RENDER_API = 'https://deriv-py-bot.onrender.com';

export async function POST(req: Request) {
  try {
    const formData = await req.formData();
    const action = formData.get('action') as string;
    if (!action || !['start', 'stop'].includes(action)) {
      return NextResponse.json({ error: 'Acción inválida' }, { status: 400 });
    }

    const res = await fetch(`${RENDER_API}/${action}`, {
      method: 'POST',
      mode: 'cors',
      headers: { 'Content-Type': 'application/json' },
    });

    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    return NextResponse.json(data);
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
