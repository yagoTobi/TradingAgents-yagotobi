export const API_BASE = import.meta.env.VITE_API_BASE ?? ''

interface ErrorEnvelope {
  detail?: string
  code?: string | null
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string | null

  constructor(message: string, status: number, code: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

export function apiUrl(path: string): string {
  if (/^https?:\/\//.test(path)) return path
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  return `${API_BASE}${normalizedPath}`
}

export async function requestJson<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(apiUrl(path), init)
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as ErrorEnvelope
    throw new ApiError(body.detail ?? `HTTP ${response.status}`, response.status, body.code ?? null)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}
