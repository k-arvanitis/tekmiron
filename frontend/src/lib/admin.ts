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
