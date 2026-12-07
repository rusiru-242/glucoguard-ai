import { cn } from "./utils";

describe("cn", () => {
  it("keeps a type-scale size next to a text colour", () => {
    expect(cn("text-title-lg", "text-fg")).toBe("text-title-lg text-fg");
    expect(cn("text-label-lg", "text-primary-fg")).toBe("text-label-lg text-primary-fg");
  });
  it("lets a later type-scale size replace an earlier one", () => {
    expect(cn("text-title-lg", "text-headline-sm")).toBe("text-headline-sm");
  });
});
