const PYTHON_API = process.env.PYTHON_API_URL ?? 'http://localhost:8000';

export async function GET() {
  let upstream: Response;
  try {
    upstream = await fetch(`${PYTHON_API}/report`, { cache: 'no-store' });
  } catch {
    return Response.json({ error: 'Backend unavailable — is the Python server running?' }, { status: 502 });
  }

  const data = await upstream.json();

  if (!upstream.ok) {
    return Response.json({ error: data.detail ?? 'Report generation failed.' }, { status: upstream.status });
  }

  return Response.json(data);
}
