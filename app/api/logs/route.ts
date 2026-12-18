import { NextResponse } from 'next/server';
import { put, list } from '@vercel/blob';

const LOGS_BLOB = 'bot-logs.json';

export async function GET() {
  try {
    const tokenConfigured = !!process.env.BLOB_READ_WRITE_TOKEN;
    let rawLogs: string[] = [];
    if (tokenConfigured) {
      const blobs = await list({ prefix: LOGS_BLOB, limit: 5 });
      const found = blobs.blobs.find((b) => b.pathname === LOGS_BLOB);
      if (found) {
        const res = await fetch(found.url, { cache: 'no-store' });
        if (res.ok) {
          const data = await res.json();
          rawLogs = Array.isArray(data.logs) ? data.logs : [];
        }
      }
    }
    return NextResponse.json({ logs: rawLogs, count: rawLogs.length, tokenConfigured });
  } catch (error: any) {
    return NextResponse.json(
      { error: error.message, logs: [], count: 0, tokenConfigured: !!process.env.BLOB_READ_WRITE_TOKEN },
      { status: 500 },
    );
  }
}

export async function POST(req: Request) {
  try {
    const { logs } = await req.json();
    if (!Array.isArray(logs)) {
      return NextResponse.json({ error: 'Body debe contener un array logs' }, { status: 400 });
    }

    await put(LOGS_BLOB, JSON.stringify({ logs, count: logs.length }), {
      access: 'private',
      contentType: 'application/json',
      cacheControl: '3600',
      addRandomSuffix: false,
      allowOverwrite: true,
    });

    return NextResponse.json({ success: true, count: logs.length });
  } catch (error: any) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }
}