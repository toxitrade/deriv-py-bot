import { NextResponse } from 'next/server';

// Almacenamiento en memoria para trades (reemplaza al blob de Vercel suspendido)
let TRADES_STORE: any[] = [];

export async function GET() {
  try {
    return NextResponse.json({ trades: TRADES_STORE, count: TRADES_STORE.length });
  } catch (error: any) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }
}

export async function POST(req: Request) {
  try {
    const newTrade = await req.json();
    TRADES_STORE = [...TRADES_STORE, newTrade].slice(-50);
    return NextResponse.json({ success: true, count: TRADES_STORE.length });
  } catch (error: any) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }
}

export async function DELETE() {
  try {
    TRADES_STORE = [];
    return NextResponse.json({ success: true, count: 0 });
  } catch (error: any) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }
}
