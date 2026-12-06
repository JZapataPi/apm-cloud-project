import { tokenStore, UNAUTHORIZED_EVENT } from '../auth/tokenStore';
import { API_BASE } from '../lib/config';

export type QueryValue = string | number | boolean | null | undefined;
export type QueryParams = Record<string, QueryValue>;

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

const STATUS_FALLBACK: Record<number, string> = {
  400: 'La solicitud no es válida.',
  401: 'Su sesión expiró. Inicie sesión de nuevo.',
  403: 'No tiene permisos para realizar esta acción.',
  404: 'El recurso solicitado no existe.',
  409: 'La operación entra en conflicto con el estado actual.',
  422: 'Revise los datos del formulario.',
  500: 'Error interno del servidor. Intente de nuevo.',
  502: 'El servidor del MES no responde. Intente en unos segundos.',
  503: 'El servicio no está disponible (base de datos sin conexión).',
  504: 'El servidor tardó demasiado en responder.',
};

export function buildUrl(path: string, query?: QueryParams): string {
  const search = new URLSearchParams();
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value === undefined || value === null || value === '') continue;
      search.set(key, String(value));
    }
  }
  const qs = search.toString();
  return `${API_BASE}${path}${qs ? `?${qs}` : ''}`;
}

/** FastAPI errors: {detail: string} or {detail: [{loc, msg}]} (default validation shape). */
function messageFromBody(body: unknown): string | null {
  if (!body || typeof body !== 'object') return null;
  const detail = (body as { detail?: unknown }).detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const fields = detail
      .map((d) => {
        if (!d || typeof d !== 'object') return null;
        const loc = (d as { loc?: unknown }).loc;
        if (!Array.isArray(loc)) return null;
        return loc.filter((p) => p !== 'body' && p !== 'query' && p !== 'path').join('.');
      })
      .filter((f): f is string => Boolean(f));
    return fields.length ? `Datos inválidos en: ${fields.join(', ')}.` : STATUS_FALLBACK[422];
  }
  return null;
}

async function toApiError(res: Response): Promise<ApiError> {
  let message: string | null = null;
  try {
    const type = res.headers.get('content-type') ?? '';
    if (type.includes('application/json')) message = messageFromBody(await res.json());
  } catch {
    // body not readable: use the fallback message
  }
  return new ApiError(
    res.status,
    message ?? STATUS_FALLBACK[res.status] ?? `Error inesperado del servidor (${res.status}).`,
  );
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  query?: QueryParams;
  body?: unknown;
  signal?: AbortSignal;
}

async function send(path: string, { method = 'GET', query, body, signal }: RequestOptions, accept: string) {
  const token = tokenStore.get();
  const headers: Record<string, string> = { Accept: accept };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;

  let res: Response;
  try {
    res = await fetch(buildUrl(path, query), {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw err;
    throw new ApiError(0, 'No se pudo conectar con el servidor del MES. Verifique la red o el servicio.');
  }

  if (res.status === 401 && token) {
    // Expired or revoked token: drop it; the auth provider sends the user to /login.
    tokenStore.clear();
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  }
  if (!res.ok) throw await toApiError(res);
  return res;
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const res = await send(path, options, 'application/json');
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

function filenameFrom(disposition: string | null, fallback: string): string {
  if (!disposition) return fallback;
  const star = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  if (star) {
    try {
      return decodeURIComponent(star[1].trim().replace(/"/g, ''));
    } catch {
      // fall through
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(disposition);
  return plain ? plain[1].trim() : fallback;
}

/**
 * Downloads a CSV through fetch so the Bearer token is sent (a plain <a href> cannot
 * add the Authorization header), then saves it from a Blob.
 */
export async function downloadCsv(path: string, query: QueryParams, fallbackName: string): Promise<string> {
  const res = await send(path, { query: { ...query, export: 'csv' } }, 'text/csv');
  const blob = await res.blob();
  const filename = filenameFrom(res.headers.get('content-disposition'), fallbackName);
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.rel = 'noopener';
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  return filename;
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error && err.message) return err.message;
  return 'Ocurrió un error inesperado.';
}
