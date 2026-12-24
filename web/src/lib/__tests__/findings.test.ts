import { describe, expect, it } from "vitest";
import experiments from "../../../public/data/experiments.json";
import manifest from "../../../public/data/manifest.json";
import { find, headline, mainFinding, modelLabel, outcomes, type Bundle } from "../findings";

const all = experiments as Bundle;
const firstFive = Object.fromEntries(Object.entries(all).filter(([k]) => /^EXP-00[1-5]-/.test(k)));

describe("headline figures", () => {
  it("come from the loaded files", () => {
    const f = headline(manifest, all);
    expect(f).toHaveLength(5);
    expect(f[0].value).toBe(manifest.n_recordings.toLocaleString("en"));
    expect(f[1].value).toBe(manifest.n_windows.toLocaleString("en"));
    expect(f[2].value).toBe(`${Object.keys(all).length}`);
    const best = Math.max(...Object.values<{ accuracy: number }>(find(all, "EXP-010").confirmation.arms).map((a) => a.accuracy));
    expect(f[3].value).toBe(`${(best * 100).toFixed(1)}%`);
  });
  it("leave out what is not loaded", () => {
    expect(headline(null, null)).toEqual([]);
    expect(headline(manifest, firstFive).map((f) => f.label)).not.toContain("Best model accuracy");
    expect(mainFinding(firstFive)).toBeNull();
  });
});

describe("experiment outcomes", () => {
  it("cover exactly the experiments in the bundle", () => {
    expect(outcomes(all).map((o) => o.id)).toEqual(Object.keys(all).map((k) => k.slice(0, 7)).sort());
    expect(outcomes(firstFive)).toHaveLength(5);
  });
  it("report the negative result and the reversal", () => {
    const by = new Map(outcomes(all).map((o) => [o.id, o.result]));
    expect(by.get("EXP-004")).toMatch(/^Not supported/);
    expect(by.get("EXP-007")).toMatch(/reversed by EXP-010$/);
  });
});

it("names models without their bracketed role", () => {
  expect(modelLabel("svm_features (EXP-001 reference)")).toBe("SVM, 14 features");
  expect(modelLabel("something_new")).toBe("something new");
});
