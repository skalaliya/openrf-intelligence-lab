import { describe, expect, it } from "vitest";
import { kilo, logTicks, niceRange, niceTicks, tickDigits } from "../ticks";

it("picks round ticks inside the range", () => {
  expect(niceTicks(0, 1)).toEqual([0, 0.2, 0.4, 0.6, 0.8, 1]);
  expect(niceTicks(-2.5, 22.5)).toEqual([0, 5, 10, 15, 20]);
  expect(niceTicks(-80, 5, 4)).toEqual([-75, -50, -25, 0]);
  expect(niceTicks(3, 3)).toEqual([3]);
});
it("adds 2 and 5 to short log ranges only", () => {
  expect(logTicks(10, 1e5)).toEqual([10, 100, 1000, 1e4, 1e5]);
  expect(logTicks(2000, 4e4)).toEqual([2000, 5000, 1e4, 2e4]);
});
it("uses just enough decimals", () => {
  expect(tickDigits([0, 0.25])).toBe(2);
  expect(tickDigits([0, 20])).toBe(0);
});

describe("niceRange", () => {
  it("widens only the open ends", () => {
    expect(niceRange(0.627, 0.896, true, true)).toEqual([0.6, 0.9]);
    expect(niceRange(0.627, 1, true, false)).toEqual([0.6, 1]);
    expect(niceRange(0, 1, false, false)).toEqual([0, 1]);
  });
});

it("distances read to three figures on axes and tooltips alike", () => {
  expect([10, 850, 1000, 5354.261084192072, 23453.295, 100000].map(kilo)).toEqual(["10", "850", "1k", "5.35k", "23.5k", "100k"]);
});
