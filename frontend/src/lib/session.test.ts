import { expect, test } from "vitest"

import { sessionTotals } from "@/lib/session"

const answer = (
  latency_s: number,
  first_token_s: number | null,
  cost_usd: number | null,
  searches: number
) => ({
  metrics: { latency_s, first_token_s, cost_usd },
  rounds: Array(searches).fill({
    tool: "search_knowledge_base",
    args: {},
    hits: [],
  }),
})

test("totals skip unknown first-token times and costs", () => {
  const t = sessionTotals([
    answer(8, 4, 0.002, 2),
    answer(12, null, null, 1),
    answer(4, 2, 0.001, 0),
  ])
  expect(t).toEqual({
    answers: 3,
    avgLatency: 8,
    maxLatency: 12,
    avgFirstToken: 3,
    cost: 0.003,
    costUnknown: 1,
    avgSearches: 1,
  })
})

test("an empty session has no totals", () => {
  expect(sessionTotals([])).toBeNull()
})
