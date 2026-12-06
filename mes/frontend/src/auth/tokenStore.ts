// JWT persisted in localStorage (versioned key) and cached in memory so every
// request does not hit storage.
const KEY = 'cremia-mes:v1:token';

let cached: string | null | undefined;

function read(): string | null {
  try {
    return window.localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export const tokenStore = {
  get(): string | null {
    if (cached === undefined) cached = read();
    return cached;
  },
  set(token: string): void {
    cached = token;
    try {
      window.localStorage.setItem(KEY, token);
    } catch {
      // Storage unavailable (private mode): keep the in-memory token only.
    }
  },
  clear(): void {
    cached = null;
    try {
      window.localStorage.removeItem(KEY);
    } catch {
      // ignore
    }
  },
};

/** Dispatched on window when the API answers 401 to an authenticated request. */
export const UNAUTHORIZED_EVENT = 'cremia-mes:unauthorized';
