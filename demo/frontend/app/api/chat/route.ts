import { NextRequest } from 'next/server';

const PYTHON_API = process.env.PYTHON_API_URL ?? 'http://localhost:8000';

export async function POST(req: NextRequest) {
  const { text, haiku, evil } = await req.json();

  const upstream = await fetch(`${PYTHON_API}/pipeline`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, haiku: !!haiku, evil: !!evil }),
  });

  if (!upstream.body) {
    return new Response('Backend unavailable', { status: 502 });
  }

  return new Response(upstream.body, {
    headers: {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache',
      'Connection': 'keep-alive',
    },
  });
}
