import type { Round, Source } from "@/lib/stream"

// A table citation's content is "SQL: ...\nResult: ..."; the result is the raw rows as text, never parsed.
function splitTable(content: string) {
  const i = content.indexOf("\nResult: ")
  return { sql: content.slice(5, i), result: content.slice(i + 9) }
}

export function Sources({
  sources,
  rounds,
  onOpen,
}: {
  sources: Source[]
  rounds?: Round[]
  onOpen: (s: Source) => void
}) {
  const unused =
    rounds?.flatMap((r) => r.hits).filter((h) => !h.cited).length ?? 0
  if (!sources.length) return null

  return (
    <div className="flex flex-col gap-1 text-xs">
      <div className="text-muted-foreground">
        Sources used · {sources.length}
      </div>
      {sources.map((s) => {
        const content = s.passages[0]?.content ?? ""
        if (content.startsWith("SQL: ")) {
          const { sql, result } = splitTable(content)
          return (
            <details
              key={s.citation_id}
              className="rounded-md border px-2 py-1"
            >
              <summary className="cursor-pointer">
                [{s.citation_id}] {s.source} · spreadsheet query
              </summary>
              <pre className="mt-1 overflow-x-auto font-mono whitespace-pre-wrap text-muted-foreground">
                {sql}
              </pre>
              <pre className="mt-1 overflow-x-auto font-mono whitespace-pre-wrap">
                {result}
              </pre>
            </details>
          )
        }
        const page = s.locations.find((l) => l.page_no)?.page_no
        const quotes = s.passages.flatMap((p) => p.quotes ?? [])
        return (
          <button
            key={s.citation_id}
            className="flex flex-col gap-1 rounded-md border px-2 py-1 text-left hover:bg-muted"
            onClick={() => onOpen(s)}
          >
            <span className="flex w-full items-center gap-2">
              [{s.citation_id}] {s.source}
              {page && ` · page ${page}`}
              <span className="ml-auto text-muted-foreground">
                Open with highlight
              </span>
            </span>
            {quotes.map((q, i) => (
              <span
                key={i}
                className="whitespace-pre-line text-muted-foreground italic"
              >
                “{q}”
              </span>
            ))}
          </button>
        )
      })}
      {unused > 0 && (
        <div className="text-muted-foreground">
          {unused} more retrieved chunks in Technical details
        </div>
      )}
    </div>
  )
}
