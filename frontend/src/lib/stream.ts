// Shapes of POST /v1/chat/stream events (see the API's chat route).
export type Location = {
  page_no: number | null
  bbox: {
    l: number
    t: number
    r: number
    b: number
    coord_origin: string
  } | null
  label: string
}
export type Source = {
  citation_id: number
  document_id: string | null
  source: string
  headings: string[]
  locations: Location[]
  passages: {
    source_ref: string
    chunk_id: string
    content: string
    quotes?: string[] // missing on chats saved before quotes were sent
    // spreadsheet lookups: the rows that were read, with their row number in the cleaned sheet
    table?: {
      columns: string[]
      rows: { row: number; cells: (string | number | boolean | null)[] }[]
    } | null
    // what the query returned, e.g. a sum: shown when no single row was read
    result?: { columns: string[]; rows: (string | number | boolean | null)[][] } | null
    locations: Location[]
  }[]
}
export type Metrics = {
  latency_s: number
  first_token_s: number | null
  cost_usd: number | null
}
export type Round = {
  tool: "search_knowledge_base" | "answer_from_tables"
  args: { query?: string; question?: string }
  hits: {
    chunk_id: string
    document_id: string | null
    source: string | null // null when the SQL read no sheet
    page_no: number | null
    score: number | null
    cited: boolean
    sql: string | null
  }[]
}
export type ChatEvent =
  | { type: "status"; text: string }
  | { type: "token"; text: string }
  | { type: "reset" }
  | {
      type: "final"
      answer: string
      sources: Source[]
      metrics: Metrics
      rounds: Round[]
    }
  | { type: "error"; detail: string }

// The stream is a POST, so no EventSource: read the body and split on the blank line after each event.
export async function readEvents(
  body: ReadableStream<Uint8Array>,
  onEvent: (e: ChatEvent) => void
) {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ""
  for (;;) {
    const { done, value } = await reader.read()
    if (done) return
    buffer += decoder.decode(value, { stream: true })
    const blocks = buffer.split("\n\n")
    buffer = blocks.pop()!
    for (const block of blocks) {
      if (block.startsWith("data: ")) onEvent(JSON.parse(block.slice(6)))
    }
  }
}
