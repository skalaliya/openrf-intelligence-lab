// The experiments bundle the Research page reads must match the schema the Python
// exporter tests use (schemas/experiments.schema.json): one contract, checked on both sides.
import Ajv2020 from "ajv/dist/2020.js";
import { describe, expect, it } from "vitest";
import schema from "../../../../schemas/experiments.schema.json";
import bundle from "../../../public/data/experiments.json";

const validate = new Ajv2020({ allErrors: true, strict: false }).compile(schema);
const copy = () => JSON.parse(JSON.stringify(bundle)) as Record<string, Record<string, unknown>>;

describe("experiments.json schema", () => {
  it("accepts the committed bundle", () => {
    expect(validate(bundle), JSON.stringify(validate.errors)).toBe(true);
  });

  it("rejects a bundle missing a field the Research page reads", () => {
    const b = copy();
    delete b["EXP-001-modulation-classification"].metrics;
    expect(validate(b)).toBe(false);
  });

  it("rejects a mismatched experiment id and a badly named entry", () => {
    const b = copy();
    b["EXP-002-window-leakage"].id = "EXP-003";
    expect(validate(b)).toBe(false);
    expect(validate({ "exp-1": { id: "EXP-001" } })).toBe(false);
  });

  it("rejects an undefined metric written as a number-like string", () => {
    const b = copy();
    (b["EXP-001-modulation-classification"] as { recording_level_accuracy: unknown }).recording_level_accuracy = "NaN";
    expect(validate(b)).toBe(false);
  });
});
