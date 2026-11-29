import assert from "node:assert/strict";
import { test } from "node:test";
import { isTimeframe, validLimit } from "../lib/timeframes.js";

test("only known timeframes", () => {
  assert.ok(isTimeframe("2h"));
  assert.ok(!isTimeframe("1m"));
  assert.ok(!isTimeframe("toString"));
});

test("limits are whole numbers from 0 to 20", () => {
  assert.ok(validLimit(0) && validLimit(20));
  for (const bad of [-1, 21, 1.5, "3", null, NaN]) assert.ok(!validLimit(bad));
});
