import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, http, HttpResponse } from "msw";
import { ApiError, postJson, WAKING_MESSAGE } from "@/api/client";
import { wakeStore } from "@/api/wake";
import { describeError } from "@/lib/errors";
import { renderAt } from "@/test/render";
import { server, url } from "@/test/server";

const READY = { ready: true, models: {} };

describe("waking up a sleeping free-plan API", () => {
  beforeEach(() => wakeStore.configure({ afterMs: 100, pollMs: 50 }));

  it("shows nothing when the API answers at once", async () => {
    renderAt("/");
    await screen.findByRole("heading", { level: 1 });
    await new Promise((r) => setTimeout(r, 300));
    expect(screen.queryByTestId("server-wake")).not.toBeInTheDocument();
  });

  it("shows the notice while /ready is slow, polls, and hides it when the API answers", async () => {
    let calls = 0;
    server.use(
      http.get(url("/ready"), async () => {
        calls += 1;
        if (calls <= 2) await delay(400); // longer than the wake delay: still asleep
        return HttpResponse.json(READY);
      }),
    );
    renderAt("/");
    const notice = await screen.findByTestId("server-wake");
    expect(notice).toHaveTextContent(
      "Waking up the server — this can take up to a minute on the free plan",
    );
    expect(screen.getByRole("progressbar", { name: "Waiting for the server" })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByTestId("server-wake")).not.toBeInTheDocument());
    expect(calls).toBeGreaterThanOrEqual(3);
  });

  it("keeps polling while the host returns gateway errors, with a Retry button", async () => {
    let up = false;
    server.use(
      http.get(url("/ready"), () =>
        up ? HttpResponse.json(READY) : new HttpResponse("Bad Gateway", { status: 502 }),
      ),
    );
    const user = userEvent.setup();
    renderAt("/");
    await screen.findByTestId("server-wake");
    up = true;
    await user.click(screen.getByRole("button", { name: /Retry now/ }));
    await waitFor(() => expect(screen.queryByTestId("server-wake")).not.toBeInTheDocument());
  });

  it("turns an unreachable API into the waking message, not an error", async () => {
    server.use(http.post(url("/predict/combined"), () => HttpResponse.error()));
    const err = await postJson("/predict/combined", {}).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).message).toBe(WAKING_MESSAGE);
    expect(describeError(err).title).toBe("The server is starting");
    expect(wakeStore.get().waking).toBe(true);
  });

  it("treats the host's 502 page as waking but keeps API problems as they are", async () => {
    server.use(
      http.post(url("/predict/combined"), () => new HttpResponse("<html>", { status: 502 })),
    );
    const gateway = (await postJson("/predict/combined", {}).catch((e: unknown) => e)) as ApiError;
    expect(gateway.message).toBe(WAKING_MESSAGE);
    wakeStore.reset();
    server.use(
      http.post(url("/predict/combined"), () =>
        HttpResponse.json(
          { type: "x", title: "Models not loaded", status: 503, detail: "loading" },
          { status: 503, headers: { "content-type": "application/problem+json" } },
        ),
      ),
    );
    const problem = (await postJson("/predict/combined", {}).catch((e: unknown) => e)) as ApiError;
    expect(describeError(problem).title).toBe("Models not loaded");
    expect(wakeStore.get().waking).toBe(false);
  });

  it("flags a slow request after the wake delay", async () => {
    server.use(
      http.post(url("/predict/combined"), async () => {
        await delay(300);
        return HttpResponse.json({});
      }),
    );
    await postJson("/predict/combined", {});
    expect(wakeStore.get().waking).toBe(true);
  });
});
