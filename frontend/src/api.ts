export type CheckState = 'checking' | 'available' | 'unavailable'

function apiBase(): string {
  const value = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'
  const relative = value.startsWith('/') && !value.startsWith('//')
  const url = new URL(value, window.location.origin)
  if (
    (!relative && !/^https?:\/\//.test(value)) ||
    !['http:', 'https:'].includes(url.protocol) ||
    url.username || url.password || url.search || url.hash || value.includes('\\')
  ) {
    throw new Error('Invalid public API base URL')
  }
  return value.replace(/\/$/, '')
}

export async function checkHealth(
  endpoint: 'live' | 'ready',
  signal: AbortSignal,
): Promise<CheckState> {
  const controller = new AbortController()
  const cancel = () => controller.abort()
  signal.addEventListener('abort', cancel, { once: true })
  if (signal.aborted) controller.abort()
  const timeout = window.setTimeout(cancel, 5000)
  try {
    const response = await fetch(`${apiBase()}/health/${endpoint}`, {
      signal: controller.signal,
      cache: 'no-store',
      credentials: 'omit',
    })
    if (!response.ok) return 'unavailable'
    const body: unknown = await response.json()
    const expected = endpoint === 'live' ? 'ok' : 'ready'
    return typeof body === 'object' && body !== null &&
      'status' in body && body.status === expected ? 'available' : 'unavailable'
  } catch {
    return 'unavailable'
  } finally {
    window.clearTimeout(timeout)
    signal.removeEventListener('abort', cancel)
  }
}
