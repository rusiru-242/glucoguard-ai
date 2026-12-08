/**
 * "Waking up the server" notice. On load the app probes GET /ready; if the API has not answered
 * within a few seconds (a free-plan host starting it again), or a request is slow or cannot
 * reach it, this notice shows elapsed time and keeps polling /ready until the API answers, then
 * refreshes the data the page asked for. Nothing is stored.
 */
import { useQueryClient } from "@tanstack/react-query";
import { Loader2, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { apiUrl } from "@/api/client";
import { probeReady, wakeStore } from "@/api/wake";
import { Button } from "@/components/ui/button";

/** about how long a free-plan start takes; the bar stays full after that */
const EXPECTED_S = 60;
/** after this long the text says the server may be down (polling continues) */
const LONG_S = 180;

export function ServerWake() {
  const state = useSyncExternalStore(wakeStore.subscribe, wakeStore.get, wakeStore.get);
  const queryClient = useQueryClient();
  const [now, setNow] = useState(() => Date.now());
  const busy = useRef(false);

  const check = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    try {
      if (await probeReady(apiUrl("/ready"))) {
        const was = wakeStore.get().waking;
        wakeStore.awake();
        if (was) void queryClient.invalidateQueries(); // re-run what failed while asleep
      } else {
        wakeStore.suspect();
      }
    } finally {
      busy.current = false;
    }
  }, [queryClient]);

  // probe once on load: the first visit after a quiet spell finds the API asleep
  useEffect(() => {
    void check();
  }, [check]);

  // while waking: poll /ready and tick the clock
  useEffect(() => {
    if (!state.waking) return;
    const poll = setInterval(() => void check(), wakeStore.pollMs);
    const tick = setInterval(() => setNow(Date.now()), 1000);
    return () => {
      clearInterval(poll);
      clearInterval(tick);
    };
  }, [state.waking, check]);

  if (!state.waking) return null;
  const elapsed = Math.max(0, Math.round((now - (state.since ?? now)) / 1000));
  const pct = Math.min(100, Math.round((elapsed / EXPECTED_S) * 100));
  return (
    <section
      role="status"
      aria-live="polite"
      aria-labelledby="server-wake-h"
      data-testid="server-wake"
      className="no-print mb-6 rounded-xl border border-primary/25 bg-secondary-container p-4 text-fg"
    >
      <div className="flex flex-wrap items-center gap-3">
        <Loader2 className="size-5 shrink-0 animate-spin text-primary" aria-hidden />
        <h2 id="server-wake-h" className="flex-1 text-label-lg">
          Waking up the server — this can take up to a minute on the free plan
        </h2>
        <Button type="button" size="sm" variant="outline" onClick={() => void check()}>
          <RefreshCw aria-hidden /> Retry now
        </Button>
      </div>
      <div
        className="mt-3 h-2 overflow-hidden rounded-full bg-surface"
        role="progressbar"
        aria-label="Waiting for the server"
        aria-valuemin={0}
        aria-valuemax={EXPECTED_S}
        aria-valuenow={Math.min(elapsed, EXPECTED_S)}
        aria-valuetext={`${elapsed} seconds`}
      >
        <div className="h-full bg-primary transition-[width]" style={{ width: `${pct}%` }} />
      </div>
      <p className="mt-2 text-body-sm text-muted" data-testid="server-wake-elapsed">
        {elapsed < LONG_S
          ? `Waiting ${elapsed} s. The page continues by itself when the server answers.`
          : `Still waiting after ${elapsed} s. The server may be down; this page keeps checking.`}
      </p>
    </section>
  );
}
