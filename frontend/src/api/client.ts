export interface ApiErrorPayload {
  code: string
  message: string
  field_errors?: Record<string, string>
  request_id?: string
}

export class ApiError extends Error {
  public readonly status: number
  public readonly code: string
  public readonly fieldErrors: Record<string, string>
  public readonly requestId: string
  public readonly isNetworkError: boolean

  constructor(
    status: number,
    payload: ApiErrorPayload,
    isNetworkError = false,
  ) {
    super(payload.message)
    this.name = 'ApiError'
    this.status = status
    this.code = payload.code
    this.fieldErrors = payload.field_errors ?? {}
    this.requestId = payload.request_id ?? ''
    this.isNetworkError = isNetworkError
  }
}

let currentCsrfToken: string | null = null
let onBackendConnectivityChange: ((reachable: boolean) => void) | null = null

export function setCsrfToken(token: string | null) {
  currentCsrfToken = token
}

export function getCsrfToken(): string | null {
  if (currentCsrfToken) return currentCsrfToken
  const match = document.cookie.match(/(?:^|;\s*)careiq_csrf=([^;]+)/)
  return match ? decodeURIComponent(match[1]) : null
}

export function registerConnectivityListener(cb: (reachable: boolean) => void) {
  onBackendConnectivityChange = cb
}

export interface RequestOptions extends RequestInit {
  idempotencyKey?: string
  isFormData?: boolean
}

export async function apiRequest<T = any>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const method = (options.method ?? 'GET').toUpperCase()
  const headers = new Headers(options.headers ?? {})

  if (!options.isFormData && options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrf = getCsrfToken()
    if (csrf) {
      headers.set('X-CSRF-Token', csrf)
    }
  }

  if (options.idempotencyKey) {
    headers.set('Idempotency-Key', options.idempotencyKey)
  }

  let res: Response
  try {
    res = await fetch(path, {
      ...options,
      method,
      headers,
      credentials: 'include',
    })
    onBackendConnectivityChange?.(true)
  } catch {
    onBackendConnectivityChange?.(false)
    throw new ApiError(
      0,
      {
        code: 'BACKEND_UNREACHABLE',
        message:
          'Local CareIQ backend is currently unreachable. Synthetic referral drafts can be saved offline and synced once reconnected.',
      },
      true,
    )
  }

  if (res.headers.get('content-type')?.includes('application/json')) {
    const data = await res.json()
    if (!res.ok) {
      throw new ApiError(res.status, {
        code: data.code ?? 'HTTP_ERROR',
        message: data.message ?? `Request failed (${res.status})`,
        field_errors: data.field_errors ?? {},
        request_id: data.request_id ?? res.headers.get('X-Request-ID') ?? '',
      })
    }
    return data as T
  }

  if (!res.ok) {
    throw new ApiError(res.status, {
      code: 'HTTP_ERROR',
      message: `Request failed with status ${res.status}`,
      request_id: res.headers.get('X-Request-ID') ?? '',
    })
  }
  return (await res.text()) as unknown as T
}
