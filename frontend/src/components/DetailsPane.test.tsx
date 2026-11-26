import { renderToStaticMarkup } from "react-dom/server"
import { expect, test } from "vitest"

import type { Turn } from "@/components/ChatPane"
import { DetailsPane, groupHits } from "@/components/DetailsPane"

let n = 0
const hit = (
  source: string | null,
  page_no: number | null,
  cited: boolean,
  document_id: string | null = null
) => ({
  chunk_id: `c${n++}`,
  document_id,
  source,
  page_no,
  score: 0.9,
  cited,
  sql: null,
})

test("groupHits merges chunks of the same document and page", () => {
  const groups = groupHits([
    hit("a.pdf", 1, true),
    hit("a.pdf", 1, true),
    hit("a.pdf", 1, false),
    hit("b.pdf", 2, false),
  ])
  expect(groups).toHaveLength(2)
  expect(groups[0].hits).toHaveLength(3)
  expect(groups[1].hits).toHaveLength(1)
})

test("details group cited documents first and collapse the rest", () => {
  const turn: Turn = {
    question: "q",
    answer: "a [1]",
    sources: [
      {
        citation_id: 1,
        document_id: "d1",
        source: "a.pdf",
        headings: [],
        locations: [],
        passages: [],
      },
    ],
    metrics: { latency_s: 1.5, first_token_s: 0.5, cost_usd: 0.001 },
    rounds: [
      {
        tool: "search_knowledge_base",
        args: { query: "remote work" },
        hits: [
          hit("a.pdf", 1, true, "d1"),
          hit("a.pdf", 1, true, "d1"),
          hit("b.pdf", 2, false),
          hit("c.pdf", 3, false),
        ],
      },
    ],
  }
  const html = renderToStaticMarkup(
    <DetailsPane turn={turn} session={[]} onClose={() => {}} />
  )
  expect(html).toContain("4 chunks from 3 documents")
  expect(html).toContain("2 cited")
  expect(html).toContain("Also retrieved, not cited")
  expect(html).toContain("a.pdf · p.1")
  expect(html).toContain("2 chunks")
  // the score is a tooltip now, not a row value
  expect(html).toContain("reranker score 0.90")
})
