const BASE = '/api/v1'

export class ApiError extends Error {
  constructor(code, detail = '') {
    super(detail || code)
    this.code = code
  }
}

export async function request(path, { params, timeout = 60000, signal, ...options } = {}) {
  const query = params ? `?${new URLSearchParams(params)}` : ''
  const signals = [AbortSignal.timeout(timeout), ...(signal ? [signal] : [])]
  let response
  try {
    response = await fetch(`${BASE}${path}${query}`, { ...options, signal: AbortSignal.any(signals) })
  } catch (cause) {
    if (signal?.aborted) throw cause
    throw new ApiError(cause.name === 'TimeoutError' ? 'timeout' : 'network')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const fallback = response.status === 422 ? 'validation' : 'server'
    throw new ApiError(data?.code ?? fallback, typeof data?.detail === 'string' ? data.detail : data?.detail?.[0]?.msg)
  }
  if (data === null) throw new ApiError('server')
  return data
}

export const post = (path, body) => request(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
export const downloadUrl = (path) => `${BASE}${path}`
