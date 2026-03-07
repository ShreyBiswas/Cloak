import { NextRequest } from 'next/server';

const PYTHON_API = process.env.PYTHON_API_URL ?? 'http://localhost:8000';

export async function POST(req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const { decision, text } = await req.json();

  const upstream = await fetch(`${PYTHON_API}/decide/${id}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ decision, text }),
  });

  const data = await upstream.json();
  return new Response(JSON.stringify(data), { status: upstream.status });
}
