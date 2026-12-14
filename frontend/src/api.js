// Thin client for the backend (see API_CONTRACT.md). The API is stateless,
// so the DXF File is sent again with every parse / estimate / export call.

// Empty means same origin: in dev Vite proxies /api to the backend; in
// production VITE_API_URL points at the deployed API.
const API = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')

async function request(path, { form, signal } = {}) {
  let res
  try {
    res = await fetch(`${API}/api${path}`, form ? { method: 'POST', body: form, signal } : { signal })
  } catch (err) {
    if (err.name === 'AbortError') throw err
    throw new Error('Could not reach the server. Check your connection and try again.')
  }
  if (!res.ok) throw new Error(await errorMessage(res))
  return res
}

// Errors carry FastAPI's `detail`: a message string, or for validation
// errors a list of {loc, msg} that we flatten into one readable line.
async function errorMessage(res) {
  try {
    const { detail } = await res.json()
    if (Array.isArray(detail)) {
      return detail.map((d) => `${d.loc?.filter((p) => p !== 'body').join('.')}: ${d.msg}`).join('; ')
    }
    if (detail) return String(detail)
  } catch {
    // Not JSON (e.g. a proxy error page): fall through to the status line.
  }
  return `Request failed (${res.status} ${res.statusText})`
}

function formData(file, fields) {
  const form = new FormData()
  form.append('file', file)
  for (const [key, value] of Object.entries(fields)) form.append(key, value)
  return form
}

export const getDefaults = () => request('/defaults').then((r) => r.json())

export const getSamples = () => request('/samples').then((r) => r.json())

// Samples go through the same flow as an upload, so wrap them in a File.
export async function getSample(name) {
  const blob = await (await request(`/samples/${encodeURIComponent(name)}`)).blob()
  return new File([blob], name, { type: 'application/dxf' })
}

export const parsePlan = (file, units, signal) =>
  request('/parse', { form: formData(file, { units }), signal }).then((r) => r.json())

export const getEstimate = (file, settingsJson, signal) =>
  request('/estimate', { form: formData(file, { settings: settingsJson }), signal }).then((r) => r.json())

export async function exportExcel(file, settingsJson) {
  const res = await request('/export', { form: formData(file, { settings: settingsJson }) })
  // Handles both filename*=UTF-8''... (non-ASCII names) and filename="...".
  const disposition = res.headers.get('Content-Disposition') ?? ''
  const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1]
  const name = encoded ? decodeURIComponent(encoded) : disposition.match(/filename="?([^";]+)"?/i)?.[1]
  return { blob: await res.blob(), name: name ?? 'estimate.xlsx' }
}
