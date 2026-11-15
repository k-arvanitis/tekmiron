import type { Metrics, Round } from "@/lib/stream"

export type Answered = { metrics: Metrics; rounds: Round[] }

const mean = (xs: number[]) =>
  xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null

// Totals over this browser session's answers (not saved: a reload starts again).
export function sessionTotals(answers: Answered[]) {
  if (!answers.length) return null
  const latencies = answers.map((a) => a.metrics.latency_s)
  const costs = answers.map((a) => a.metrics.cost_usd)
  return {
    answers: answers.length,
    avgLatency: mean(latencies)!,
    maxLatency: Math.max(...latencies),
    avgFirstToken: mean(answers.flatMap((a) => a.metrics.first_token_s ?? [])),
    cost: costs.reduce<number>((sum, c) => sum + (c ?? 0), 0),
    costUnknown: costs.filter((c) => c == null).length,
    avgSearches: mean(answers.map((a) => a.rounds.length))!,
  }
}
