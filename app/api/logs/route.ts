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

export async function GET() {
  try {
    const data = await readBlob(LOGS_BLOB);
    const rawLogs: string[] = data?.logs ?? [];
    return NextResponse.json({ logs: rawLogs, count: rawLogs.length });
  } catch (error: any) {
    return NextResponse.json({ error: error.message, logs: [], count: 0 }, { status: 500 });
  }
}