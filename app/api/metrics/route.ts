import { NextResponse } from 'next/server';

// Endpoint de métricas sin depender de blob de Vercel (store agotado)
// Los datos se obtienen del proxy /api/trades que lee de Render
export async function GET() {
  try {
    const res = await fetch("https://deriv-py-bot.onrender.com/status", {
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
    });
    if (!res.ok) {
      return NextResponse.json({ error: `Render ${res.status}` }, { status: 500 });
    }
    const data = await res.json();
    const trades = Array.isArray(data.trades) ? data.trades : [];

    const totalTrades = trades.length;
    const wins = trades.filter((t: any) => t.win === true || t.resultado === 'WIN').length;
    const losses = trades.filter((t: any) => t.win === false || t.resultado === 'LOSS').length;
    const pending = totalTrades - wins - losses;

    const totalPnL = trades.reduce((acc: number, t: any) => acc + (Number(t.pnl) || 0), 0);
    const winRate = totalTrades > 0 ? (wins / totalTrades) * 100 : 0;
    const winLossRatio = losses > 0 ? wins / losses : wins;

    return NextResponse.json({
      totalTrades,
      wins,
      losses,
      pending,
      totalPnL,
      winRate: Number(winRate.toFixed(2)),
      winLossRatio: Number(winLossRatio.toFixed(2)),
      source: "render",
    });
  } catch (error: any) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }
}
