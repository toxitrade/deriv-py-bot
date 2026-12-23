// Almacenamiento en memoria para config (reemplaza al blob de Vercel suspendido)
let CONFIG_STORE: any = null;

export async function GET() {
  try {
    const config = CONFIG_STORE || {
      symbol: 'frxXAUUSD',
      stake: 10.0,
      hma_period: 20,
      flow_period: 14,
      flow_smooth: 3,
      flow_threshold: 0.7,
      mode: 'multiplier',
      multiplier: 100,
      tp_pct: 0.001,
      sl_pct: 0.0015,
    };
    return NextResponse.json(config);
  } catch (error: any) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }
}

export async function POST(req: Request) {
  try {
    const newConfig = await req.json();
    CONFIG_STORE = newConfig;
    return NextResponse.json({ success: true, config: newConfig });
  } catch (error: any) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }
}
