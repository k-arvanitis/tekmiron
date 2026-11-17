import { useEffect, useState } from "react"

import { Badge } from "@/components/ui/badge"
import { DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api, type Doc } from "@/lib/api"

type Cell = string | number | boolean | null
type Sheet = {
  sheet: string
  metadata: {
    metadata_rows: number[]
    header_rows: number[]
    units_row: number | null
    data_start_row: number
    notes: string[]
    table_description: string
  }
  raw_rows: Cell[][]
  cleaned_columns: string[]
  cleaned_rows: Cell[][]
  total_rows: number
}

function Table({
  header,
  rows,
  rowClass,
  offset = 0,
}: {
  header?: string[]
  rows: Cell[][]
  rowClass?: (i: number) => string
  offset?: number // row number of the first row shown
}) {
  return (
    <table className="w-max border-collapse font-mono text-[11px] [&_td,&_th]:border [&_td,&_th]:px-1.5 [&_td,&_th]:py-0.5 [&_th]:text-left">
      {header && (
        <thead>
          <tr>
            <th className="text-muted-foreground">#</th>
            {header.map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
      )}
      <tbody>
        {rows.map((row, i) => (
          <tr key={i} className={rowClass?.(i)}>
            <td className="text-muted-foreground">{offset + i}</td>
            {row.map((cell, j) => (
              <td key={j}>{cell === null ? "" : String(cell)}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

// A spreadsheet as it is in the file (left) and as cleaned for SQL (right), first rows only.
// With focus (opened from a citation) the cleaned table starts just above the cited rows and marks them.
export function SheetInspector({
  doc,
  focus,
}: {
  doc: Doc
  focus?: { sheet: string; rows: number[] } | null
}) {
  const [sheets, setSheets] = useState<Sheet[] | null>(null)
  const start = focus ? Math.max(0, Math.min(...focus.rows) - 5) : 0

  useEffect(() => {
    api(`/v1/documents/${doc.id}/sheets?start=${start}`)
      .then((r) => r.json())
      .then(setSheets)
  }, [doc, start])

  return (
    <>
      <DialogHeader>
        <DialogTitle>{doc.file_name}</DialogTitle>
      </DialogHeader>
      {sheets && (
        <Tabs
          defaultValue={focus?.sheet ?? sheets[0].sheet}
          className="min-h-0 flex-1"
        >
          <TabsList>
            {sheets.map((s) => (
              <TabsTrigger key={s.sheet} value={s.sheet}>
                {s.sheet}
              </TabsTrigger>
            ))}
          </TabsList>
          {sheets.map((s) => {
            const m = s.metadata
            return (
              <TabsContent
                key={s.sheet}
                value={s.sheet}
                className="flex min-h-0 flex-col gap-3"
              >
                <p className="text-xs text-muted-foreground">
                  {m.table_description}
                </p>
                {m.notes.length > 0 && (
                  <div className="rounded-md border px-3 py-2 text-xs">
                    <h3 className="font-medium">Extracted notes</h3>
                    <ul className="mt-1 list-disc pl-4 text-muted-foreground">
                      {m.notes.map((note, i) => (
                        <li key={i}>{note}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <div className="flex flex-wrap gap-1">
                  <Badge variant="outline">
                    notes rows {m.metadata_rows.join(", ") || "none"}
                  </Badge>
                  <Badge variant="outline">
                    header row {m.header_rows.join(", ")}
                  </Badge>
                  <Badge variant="outline">
                    data from row {m.data_start_row}
                  </Badge>
                  <Badge variant="outline">
                    {s.total_rows} rows · showing {start}–
                    {start + s.cleaned_rows.length - 1}
                  </Badge>
                </div>
                <div className="grid min-h-0 flex-1 grid-cols-2 gap-4">
                  <div className="flex min-h-0 flex-col gap-1">
                    <h3 className="text-xs font-medium">As in the file</h3>
                    <div className="min-h-0 overflow-auto">
                      <Table
                        rows={s.raw_rows}
                        rowClass={(i) =>
                          m.metadata_rows.includes(i)
                            ? "italic text-muted-foreground"
                            : m.header_rows.includes(i)
                              ? "text-amber-500"
                              : ""
                        }
                      />
                    </div>
                  </div>
                  <div className="flex min-h-0 flex-col gap-1">
                    <h3 className="text-xs font-medium">Cleaned for SQL</h3>
                    <div className="min-h-0 overflow-auto">
                      <Table
                        header={s.cleaned_columns}
                        rows={s.cleaned_rows}
                        offset={start}
                        rowClass={(i) =>
                          focus?.sheet === s.sheet &&
                          focus.rows.includes(start + i)
                            ? "bg-yellow-300/15"
                            : ""
                        }
                      />
                    </div>
                  </div>
                </div>
              </TabsContent>
            )
          })}
        </Tabs>
      )}
    </>
  )
}
