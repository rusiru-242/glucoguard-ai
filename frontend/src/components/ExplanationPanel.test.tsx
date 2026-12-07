import { withoutPrototypeNotice } from "@/lib/format";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CombinedResult, Explanation } from "@/api/types";
import { fixtures } from "@/test/server";
import { ExplanationPanel, LESS_CERTAIN } from "./ExplanationPanel";

const combined = fixtures.combined as unknown as CombinedResult;
const explanation = combined.modules.complications.complications.kidney!.explanation!;

describe("explanation panel", () => {
  it("sizes and labels bars by share and direction only", () => {
    const { container } = render(<ExplanationPanel explanation={explanation} />);
    const items = [...explanation.top_increasing, ...explanation.top_decreasing];
    const bars = [...container.querySelectorAll<HTMLElement>("[data-share]")];
    expect(bars).toHaveLength(items.length);
    bars.forEach((bar, i) => {
      expect(Number(bar.dataset.share)).toBeCloseTo(items[i]!.share, 5);
    });
    expect(screen.getAllByText(/raised the estimate|lowered the estimate/).length).toBeGreaterThan(
      0,
    );
  });

  it("never shows raw SHAP values, base values or model outputs", () => {
    const { container } = render(<ExplanationPanel explanation={explanation} />);
    const text = container.textContent ?? "";
    const raw = explanation as unknown as Record<string, unknown>;
    const values = [
      ...[...explanation.top_increasing, ...explanation.top_decreasing].map((i) => i.contribution),
      ...explanation.waterfall.steps.map((s) => s.contribution),
      raw.base_value as number,
      raw.model_output as number,
    ];
    for (const v of values) {
      for (const digits of [2, 3, 4]) {
        const s = Math.abs(v).toFixed(digits);
        if (Number(s) === 0) continue;
        expect(text).not.toContain(s);
      }
    }
  });

  it("shows grouped display names and the plain-language text", () => {
    render(<ExplanationPanel explanation={explanation} />);
    // the API text ends with the research-prototype sentence; the site footer carries it instead
    expect(
      screen.getByText(withoutPrototypeNotice(explanation.text), { exact: false }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Research prototype/i)).toBeNull();
    const group = [...explanation.top_increasing, ...explanation.top_decreasing].find(
      (i) => i.kind === "group",
    );
    if (group) expect(screen.getAllByText(group.name, { exact: false }).length).toBeGreaterThan(0);
  });

  it("adds the less-certain note when values were not provided", () => {
    const e: Explanation = {
      ...explanation,
      not_provided: {
        features: ["HDL cholesterol"],
        direction: "higher",
        share: 12.5,
        contribution: 0.3,
      },
      notes: [...explanation.notes, LESS_CERTAIN],
    };
    render(<ExplanationPanel explanation={e} />);
    expect(screen.getByRole("note")).toHaveTextContent(LESS_CERTAIN);
    expect(screen.getByText(/Values not provided \(HDL cholesterol\): 12.5%/)).toBeInTheDocument();
  });
});
