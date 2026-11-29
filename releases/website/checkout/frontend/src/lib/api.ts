/** Shared Clerk-authenticated API client for DISHA 8.2 Merchant & Super Admin SaaS. */

export const API_ORIGIN =
  import.meta.env.VITE_DISHA_API_ORIGIN || 'https://checkout.disha8-2.thenitishkr.in'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export async function apiRequest<T>(
  path: string,
  getToken: () => Promise<string | null>,
  options: RequestInit = {}
): Promise<T> {
  const token = await getToken().catch(() => null)
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  }

  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }
  if (options.body && !(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }

  const url = path.startsWith('http') ? path : `${API_ORIGIN}/api${path.startsWith('/') ? path : `/${path}`}`
  const res = await fetch(url, { ...options, headers })

  if (res.status === 204) {
    return null as T
  }

  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new ApiError(res.status, data?.detail || `Request failed (${res.status})`)
  }
  return data as T
}
