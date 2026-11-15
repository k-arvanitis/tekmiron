import { expect, test } from "vitest"

import { highlightBox } from "@/lib/bbox"

// The PO total line from a live answer, on an A4 page (842 pt high).
const bbox = { l: 82.67, t: 512.33, r: 241.33, b: 497.67, coord_origin: "BOTTOMLEFT" }

test("flips the y axis and keeps size at scale 1", () => {
  const box = highlightBox(bbox, 842, 1)
  expect(box.left).toBeCloseTo(82.67)
  expect(box.top).toBeCloseTo(842 - 512.33)
  expect(box.width).toBeCloseTo(158.66)
  expect(box.height).toBeCloseTo(14.66)
})

test("scales every side", () => {
  const box = highlightBox(bbox, 842, 2)
  expect(box.top).toBeCloseTo((842 - 512.33) * 2)
  expect(box.width).toBeCloseTo(158.66 * 2)
})
