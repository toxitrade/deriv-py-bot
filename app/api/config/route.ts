// Almacenamiento en memoria para config (reemplaza al blob de Vercel suspendido)
let CONFIG_STORE: any = null;

export async function GET() {
  try {
    const config = CONFIG_STORE || {
      symbol: '1HZ50V',
      stake: 0.5,
      hma_period: 150,
      martingale_multiplier: 2.4,
      max_martingale_steps: 8,
      duration: 1,
      duration_unit: 'm',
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
