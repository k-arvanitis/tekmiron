import type { Round, Source } from "@/lib/stream"

// A table citation's content is "SQL: ...\nResult: ..."; the result is the raw rows as text, never parsed.
function splitTable(content: string) {
  const i = content.indexOf("\nResult: ")
  return { sql: content.slice(5, i), result: content.slice(i + 9) }
}

type Cell = string | number | boolean | null

// Rows a spreadsheet citation read (tinted) or what its query returned.
function MiniTable({
  columns,
  rows,
  tint,
}: {
  columns: string[]
  rows: Cell[][]
  tint: boolean
}) {
  return (
    <div className="mt-1 overflow-x-auto">
      <table className="w-max border-collapse text-[11px] [&_td,&_th]:border [&_td,&_th]:px-1.5 [&_td,&_th]:py-0.5 [&_th]:text-left">
        <thead>
          <tr>
            {columns.map((c, i) => (
              <th key={i} className="text-muted-foreground">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className={tint ? "bg-yellow-300/10" : ""}>
              {row.map((cell, j) => (
                <td key={j}>{cell === null ? "" : String(cell)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Sources({
  sources,
  rounds,
  onOpen,
  onOpenSheet,
}: {
  sources: Source[]
  rounds?: Round[]
  onOpen: (s: Source) => void
  onOpenSheet: (documentId: string, sheet: string, rows: number[]) => void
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
          const { result: raw } = splitTable(content)
          const table = s.passages[0]?.table
          const shown = s.passages[0]?.result
          return (
            <details
              key={s.citation_id}
              className="rounded-md border px-2 py-1"
            >
              <summary className="cursor-pointer">
                [{s.citation_id}] {s.source}
                {s.headings[0] && ` · sheet ${s.headings[0]}`}
              </summary>
              {table || shown ? (
                <>
                  <MiniTable
                    columns={(table ?? shown!).columns}
                    rows={
                      table ? table.rows.map((r) => r.cells) : shown!.rows
                    }
                    tint={!!table}
                  />
                  {table && s.document_id && s.headings[0] && (
                    <button
                      className="mt-1 text-muted-foreground underline"
                      onClick={() =>
                        onOpenSheet(
                          s.document_id!,
                          s.headings[0],
                          table.rows.map((r) => r.row)
                        )
                      }
                    >
                      Open in spreadsheet
                    </button>
                  )}
                </>
              ) : (
                <pre className="mt-1 overflow-x-auto font-mono whitespace-pre-wrap">
                  {raw}
                </pre>
              )}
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
