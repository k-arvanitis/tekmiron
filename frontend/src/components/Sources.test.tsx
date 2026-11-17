import { renderToStaticMarkup } from "react-dom/server"
import { expect, test } from "vitest"

import { Sources } from "@/components/Sources"
import type { Source } from "@/lib/stream"

const tableSource = (
  table: Source["passages"][0]["table"],
  result?: Source["passages"][0]["result"]
): Source => ({
  citation_id: 1,
  document_id: "doc_1",
  source: "Salary_Bands_2026",
  headings: ["Salary Bands"],
  locations: [],
  passages: [
    {
      source_ref: "S1",
      chunk_id: "c1",
      content: 'SQL: SELECT min_gbp FROM t\nResult: [(49600,)]',
      locations: [],
      table,
      result,
    },
  ],
})

const html = (source: Source) =>
  renderToStaticMarkup(
    <Sources sources={[source]} onOpen={() => {}} onOpenSheet={() => {}} />
  )

test("a spreadsheet lookup shows the rows it read, never the SQL", () => {
  const out = html(
    tableSource({
      columns: ["department", "level", "min_gbp"],
      rows: [{ row: 4, cells: ["IT", "Senior", 49600] }],
    })
  )
  expect(out).toContain("<th")
  expect(out).toContain("Senior")
  expect(out).toContain("Open in spreadsheet")
  expect(out).not.toContain("SELECT")
})

test("a sum shows its result as a table, not as Python text", () => {
  const out = html(
    tableSource(null, { columns: ["total"], rows: [[2050000]] })
  )
  expect(out).toContain("<th")
  expect(out).toContain("2050000")
  expect(out).not.toContain("[(")
  expect(out).not.toContain("Open in spreadsheet")
})

test("without any structured result the raw text is the fallback", () => {
  expect(html(tableSource(null))).toContain("[(49600,)]")
})
