// Rows of the admin endpoints (turn_log): metrics only, no question text.
export type Turn = {
  id: number
  created_at: string
  user_id: string
  status: string
  error_type: string | null
  error_detail: string | null
  latency_s: number | null
  cost_usd: number | null
  search_calls: number | null
  unsupported: string[] | null
  trace_id: string | null
}

export type ErrorDay = {
  day: string
  status: string
  error_type: string | null
  turns: number
}

export const seconds = (s: number | null) =>
  s === null ? "–" : `${s.toFixed(1)} s`

export const usd = (c: number | null) =>
  c === null ? "–" : `$${c.toFixed(4)}`

export const when = (iso: string) =>
  new Date(iso).toLocaleString([], { dateStyle: "short", timeStyle: "short" })

// Plain words for the status values the backend writes.
const STATUS_LABELS: Record<string, string> = {
  answered: "Answered",
  abstained: "No answer found",
  declined: "Declined",
  error: "Error",
  validation_failed: "Citation check failed",
  cancelled: "Stopped by user",
}

export const statusLabel = (status: string) => STATUS_LABELS[status] ?? status

export const isFailure = (status: string) =>
  status === "error" || status === "validation_failed"

// Aggregates of GET /v1/admin/overview: one object per day and one for the whole window.
export type Totals = {
  turns: number
  users: number
  answered: number
  abstained: number
  failed: number
  unsupported: number
  latency_p50: number | null
  latency_p95: number | null
  cost_p50: number | null
  cost_total: number
}

export type Overview = { days: (Totals & { day: string })[]; total: Totals }

export const share = (part: number, whole: number) =>
  whole === 0 ? "–" : `${Math.round((part / whole) * 100)}%`
