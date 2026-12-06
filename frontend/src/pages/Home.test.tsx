import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import referencesMd from "../../../documentation/references.md?raw";
import { BANNER_TEXT } from "@/components/ResearchBanner";
import { renderAt } from "@/test/render";
import { fixtures } from "@/test/server";

describe("home and layout", () => {
  it("shows the research banner, the modules and live API status", async () => {
    renderAt("/");
    expect(screen.getAllByText(BANNER_TEXT).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Detect → Protect → Predict/).length).toBeGreaterThan(0);
    for (const m of fixtures.models.models.filter((x) => x.served_by_default)) {
      expect((await screen.findAllByText(m.id, { exact: false })).length).toBeGreaterThan(0);
    }
  });

  it("shows the about page with live fairness flags", async () => {
    renderAt("/about");
    expect(await screen.findByTestId("fairness-flags")).toBeInTheDocument();
    expect(await screen.findAllByText(/Subgroup/)).not.toHaveLength(0);
  });

  it("renders the citations from documentation/references.md", async () => {
    renderAt("/about");
    const refs = await screen.findByTestId("references");
    const items = referencesMd.split("\n").filter((l) => l.startsWith("- "));
    expect(refs.querySelectorAll("li")).toHaveLength(items.length);
    for (const doi of ["10.1155/2014/781670", "10.24432/C5230J", "10.1056/NEJMoa2102953"]) {
      expect(refs.querySelector(`a[href="https://doi.org/${doi}"]`)).not.toBeNull();
    }
  });
});
