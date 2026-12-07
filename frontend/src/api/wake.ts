/**
 * Is the API awake? A free-plan host (Render) stops the API after 15 minutes without traffic
 * and takes up to about a minute to start it again. When a request has had no answer after
 * WAKE_AFTER_MS, or cannot reach the API at all, the app shows "Waking up the server" and polls
 * GET /ready until the API answers, instead of showing an error.
 *
 * A tiny external store (useSyncExternalStore): no patient data, nothing persisted.
 */
export const WAKE_AFTER_MS = 3000;
export const POLL_MS = 3000;

export interface WakeState {
  waking: boolean;
  /** when the current wait started (ms since epoch), null when awake */
  since: number | null;
}

let state: WakeState = { waking: false, since: null };
const listeners = new Set<() => void>();
const settings = { afterMs: WAKE_AFTER_MS, pollMs: POLL_MS };

function set(next: WakeState) {
  state = next;
  for (const l of listeners) l();
}

export const wakeStore = {
  subscribe(listener: () => void): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  get: (): WakeState => state,
  /** a request was slow or could not reach the API */
  suspect(): void {
    if (!state.waking) set({ waking: true, since: Date.now() });
  },
  /** /ready answered */
  awake(): void {
    if (state.waking) set({ waking: false, since: null });
  },
  /** tests: shorter waits */
  configure(next: Partial<typeof settings>): void {
    Object.assign(settings, next);
  },
  reset(): void {
    Object.assign(settings, { afterMs: WAKE_AFTER_MS, pollMs: POLL_MS });
    set({ waking: false, since: null });
  },
  get afterMs(): number {
    return settings.afterMs;
  },
  get pollMs(): number {
    return settings.pollMs;
  },
};

/** Calls ``wakeStore.suspect()`` if ``work`` has not settled after the wake delay. */
export async function watchSlow<T>(work: Promise<T>): Promise<T> {
  const timer = setTimeout(() => wakeStore.suspect(), wakeStore.afterMs);
  try {
    return await work;
  } finally {
    clearTimeout(timer);
  }
}

/** One readiness probe: true when GET /ready answers 200 within the wake delay. */
export async function probeReady(readyUrl: string): Promise<boolean> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), wakeStore.afterMs);
  try {
    const res = await fetch(readyUrl, { cache: "no-store", signal: ctrl.signal });
    // read the (small) body: an unread body keeps the request open in the browser
    await res.text();
    return res.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}
