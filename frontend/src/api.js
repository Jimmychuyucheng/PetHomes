// Thin wrapper around the FastAPI REST API.
export async function api(method, path, body) {
  const res = await fetch(`/api${path}`, {
    method,
    headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  let data = null
  try { data = await res.json() } catch { /* empty body */ }
  if (!res.ok) {
    const msg = data?.message || (Array.isArray(data?.detail) ? data.detail.map(d => d.msg).join(', ') : data?.detail) || res.statusText
    throw new Error(msg)
  }
  return data
}
