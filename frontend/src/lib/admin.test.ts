import { expect, test } from "vitest"

import { isFailure, seconds, statusLabel, usd } from "@/lib/admin"

test("unknown latency and cost show a dash", () => {
  expect(seconds(null)).toBe("–")
  expect(usd(null)).toBe("–")
})

test("latency has one decimal and cost four", () => {
  expect(seconds(3.98)).toBe("4.0 s")
  expect(usd(0.0011983)).toBe("$0.0012")
})

test("only errors and failed citation checks count as failures", () => {
  expect(["error", "validation_failed"].every(isFailure)).toBe(true)
  expect(
    ["answered", "abstained", "declined", "cancelled"].some(isFailure)
  ).toBe(false)
})

test("an unknown status is shown as it is", () => {
  expect(statusLabel("abstained")).toBe("No answer found")
  expect(statusLabel("new_status")).toBe("new_status")
})
