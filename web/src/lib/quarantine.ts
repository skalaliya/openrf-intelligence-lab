// quarantine.json: every recording validation did not PASS (see docs/data-quality.md).
// FAIL recordings are excluded from every dataset; WARN recordings are kept and flagged.

export interface QuarantineEntry { recording_id: string; status: "WARN" | "FAIL"; issues: string[] }
export interface Quarantine {
  n: number; PASS: number; WARN: number; FAIL: number;
  policy: { FAIL: string; WARN: string };
  recordings: QuarantineEntry[];
}

/** The kind of an issue: its text with every number and parenthesised detail removed,
 *  so "clipping on 0.58% of samples (ADC over-range)" and "... 3.74% ..." are both "clipping". */
export function issueKind(issue: string): string {
  return issue
    .replace(/ on -?[\d.]+% of samples/, "")
    .replace(/\s*\([^)]*\)/g, "")
    .replace(/-?\d+(\.\d+)?%?/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

/** Count recordings per issue kind, most frequent first (ties alphabetical). */
export function issueCounts(q: Quarantine): { kind: string; count: number }[] {
  const counts = new Map<string, number>();
  for (const r of q.recordings) {
    for (const k of new Set(r.issues.map(issueKind))) counts.set(k, (counts.get(k) ?? 0) + 1);
  }
  return [...counts.entries()]
    .map(([kind, count]) => ({ kind, count }))
    .sort((a, b) => b.count - a.count || a.kind.localeCompare(b.kind));
}
