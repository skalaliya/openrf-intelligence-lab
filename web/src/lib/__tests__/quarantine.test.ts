import { describe, expect, it } from "vitest";
import { issueCounts, issueKind, type Quarantine } from "../quarantine";

describe("quarantine report", () => {
  it("groups issues by kind, ignoring the measured values", () => {
    expect(issueKind("clipping on 0.58% of samples (ADC over-range)")).toBe("clipping");
    expect(issueKind("strong DC component (-19.4 dBc)")).toBe("strong DC component");
    expect(issueKind("10 non-finite samples")).toBe("non-finite samples");
    expect(issueKind("no provenance label; treated as SIMULATED")).toBe("no provenance label; treated as SIMULATED");
  });

  it("counts each recording once per kind, most frequent first", () => {
    const q: Quarantine = {
      n: 5, PASS: 2, WARN: 2, FAIL: 1,
      policy: { FAIL: "excluded from every dataset", WARN: "kept, flagged" },
      recordings: [
        { recording_id: "c", status: "FAIL", issues: ["all-zero recording"] },
        { recording_id: "a", status: "WARN", issues: ["strong DC component (-19.4 dBc)"] },
        { recording_id: "b", status: "WARN", issues: ["strong DC component (-3.0 dBc)", "clipping on 1.00% of samples (ADC over-range)"] },
      ],
    };
    expect(issueCounts(q)).toEqual([
      { kind: "strong DC component", count: 2 },
      { kind: "all-zero recording", count: 1 },
      { kind: "clipping", count: 1 },
    ]);
  });
});
