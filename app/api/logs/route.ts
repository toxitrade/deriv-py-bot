import { NextResponse } from 'next/server';

const BLOB_TOKEN = process.env.BLOB_READ_WRITE_TOKEN;
const LOGS_BLOB = 'bot-logs.json';

async function readBlob(filename: string) {
  if (!BLOB_TOKEN) return null;
  const res = await fetch(`https://blob.vercel-storage.com/${filename}`, {
    headers: { Authorization: `Bearer ${BLOB_TOKEN}` },
    cache: 'no-store',
  });
  if (!res.ok) return null;
  return await res.json();
}

async function writeBlob(filename: string, data: any) {
  if (!BLOB_TOKEN) throw new Error('BLOB_READ_WRITE_TOKEN not configured');
  const res = await fetch(`https://blob.vercel-storage.com/${filename}`, {
    method: 'PUT',
    headers: {
      Authorization: `Bearer ${BLOB_TOKEN}`,
      'Content-Type': 'application/json',
      'x-blob-content-type': 'application/json',
      'x-blob-cache-control': '3600',
    },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.text().catch(() => '');
    throw new Error(`Blob write failed: ${res.status} ${err}`);
  }
  return await res.json();
}

export async function GET() {
  try {
    const data = await readBlob(LOGS_BLOB);
    const rawLogs: string[] = data?.logs ?? [];
    return NextResponse.json({ logs: rawLogs, count: rawLogs.length, tokenConfigured: !!BLOB_TOKEN });
  } catch (error: any) {
    return NextResponse.json({ error: error.message, logs: [], count: 0, tokenConfigured: !!BLOB_TOKEN }, { status: 500 });
  }
}

export async function POST(req: Request) {
  try {
    const { logs } = await req.json();
    if (!Array.isArray(logs)) {
      return NextResponse.json({ error: 'Body debe contener un array logs' }, { status: 400 });
    }
    await writeBlob(LOGS_BLOB, { logs, count: logs.length });
    return NextResponse.json({ success: true, count: logs.length });
  } catch (error: any) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }
}