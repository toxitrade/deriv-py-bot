// Almacenamiento en memoria para config (reemplaza al blob de Vercel suspendido)
let CONFIG_STORE: any = null;

export async function GET() {
  try {
    const config = CONFIG_STORE || {
      symbol: 'frxXAUUSD',
      stake: 0.50,
      hma_period: 10,
      flow_period: 10,
      flow_smooth: 5,
      flow_threshold: 0.2,
      mode: 'multiplier',
      multiplier: 500,
      tp_pct: 0.008,
      sl_pct: 0.001,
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
