// Restringe las solicitudes a la API local. Los errores se muestran como texto de React.
export class ApiError extends Error {
  constructor(public status: number, public data: unknown) {
    const messages = data && typeof data === 'object'
      ? Object.entries(data).filter(([key]) => key !== 'candidates').flatMap(([, value]) => {
        const text = typeof value === 'string' ? value : Array.isArray(value) ? value.filter(v => typeof v === 'string').join(' ') : ''
        return text ? [text] : []
      })
      : []
    super(messages.join(' ') || (status === 403 ? 'No tienes permiso para esta operación.' : 'No se pudo completar la solicitud.'))
  }
}

export async function raw(path: string, options: RequestInit = {}, token?: string): Promise<Response> {
  const base = new URL('/api/v1/', window.location.origin)
  const url = new URL(path, base)
  if (url.origin !== base.origin || !url.pathname.startsWith(base.pathname)) throw new Error('Ruta de API inválida.')
  const headers = new Headers(options.headers)
  if (token) headers.set('Authorization', 'Bearer ' + token)
  if (options.body && typeof options.body === 'string') headers.set('Content-Type', 'application/json')
  let response: Response
  try {
    response = await fetch(url, { ...options, headers, cache: 'no-store', redirect: 'error' })
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new Error('No se pudo conectar con la plataforma. Inténtalo de nuevo.')
  }
  if (!response.ok) throw new ApiError(response.status, await response.json().catch(() => null))
  return response
}

export const json = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) })
export const pathWith = (path: string, params: Record<string, string | number>) =>
  path + '?' + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '').map(([k, v]) => [k, String(v)])).toString()
