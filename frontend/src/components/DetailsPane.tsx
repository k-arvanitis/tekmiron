import { XIcon } from "lucide-react"

import type { Turn } from "@/components/ChatPane"
import { Button } from "@/components/ui/button"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { sessionTotals, type Answered } from "@/lib/session"
import type { Round, Source } from "@/lib/stream"

export function DetailsPane({
  turn,
  session,
  onClose,
  onOpenSource,
}: {
  turn?: Turn
  session: Answered[]
  onClose: () => void
  onOpenSource?: (source: Source) => void
}) {
  return (
    <aside className="relative flex w-90 shrink-0 flex-col gap-4 overflow-y-auto border-l bg-sidebar p-4 text-xs">
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label="Close details"
        className="absolute top-3 right-3"
        onClick={onClose}
      >
        <XIcon />
      </Button>
      <Tabs defaultValue="details" className="gap-4">
        <TabsList>
          <TabsTrigger value="details">Technical details</TabsTrigger>
          <TabsTrigger value="session">Session</TabsTrigger>
        </TabsList>
        <TabsContent value="details" className="flex flex-col gap-4">
          <Details turn={turn} onOpenSource={onOpenSource} />
        </TabsContent>
        <TabsContent value="session">
          <Session answers={session} />
        </TabsContent>
      </Tabs>
    </aside>
  )
}

function Session({ answers }: { answers: Answered[] }) {
  const t = sessionTotals(answers)
  if (!t)
    return (
      <p className="text-muted-foreground">
        Totals over the answers you get in this browser session.
      </p>
    )
  const seconds = (s: number | null) => (s != null ? `${s.toFixed(1)} s` : "–")
  const unknown = t.costUnknown ? ` (+${t.costUnknown} unknown)` : ""
  const rows: [string, string][] = [
    ["Answers", String(t.answers)],
    ["Average latency", seconds(t.avgLatency)],
    ["Slowest", seconds(t.maxLatency)],
    ["Average first token", seconds(t.avgFirstToken)],
    ["Total cost", "$" + t.cost.toFixed(4) + unknown],
    ["Searches per answer", t.avgSearches.toFixed(1)],
  ]
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
      {rows.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-muted-foreground">{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  )
}

type Hit = Round["hits"][number]

type HitGroup = {
  key: string
  source: string | null
  page_no: number | null
  document_id: string | null
  hits: Hit[]
}

// One row per document+page, not per chunk: chunks from the same page are
// duplicates to a reader. Cited groups render first, as clickable rows.
export function groupHits(hits: Hit[]): HitGroup[] {
  const groups = new Map<string, HitGroup>()
  for (const h of hits) {
    const key = `${h.source ?? ""}|${h.page_no ?? ""}|${h.document_id ?? ""}`
    const g = groups.get(key) ?? {
      key,
      source: h.source,
      page_no: h.page_no,
      document_id: h.document_id,
      hits: [],
    }
    g.hits.push(h)
    groups.set(key, g)
  }
  return [...groups.values()]
}

const groupLabel = (g: HitGroup) =>
  `${g.source ?? "Spreadsheet query"}${g.page_no ? ` · p.${g.page_no}` : ""}`

const topScore = (g: HitGroup) => Math.max(...g.hits.map((h) => h.score ?? 0))

const seconds = (s: number | null) => (s != null ? `${s.toFixed(1)} s` : "–")
const cost = (c: number | null) => (c != null ? `$${c.toFixed(4)}` : "–")

function Details({
  turn,
  onOpenSource,
}: {
  turn?: Turn
  onOpenSource?: (source: Source) => void
}) {
  const m = turn?.metrics

  if (!m)
    return (
      <p className="text-muted-foreground">
        Details are shown for answers given in this session, or saved with
        their metrics. Click an answer to select it.
      </p>
    )

  const rounds = turn.rounds ?? []
  const hits = rounds.flatMap((r) => r.hits)
  const docs = new Set(hits.map((h) => h.source).filter(Boolean))
  const citedCount = hits.filter((h) => h.cited).length

  return (
    <>
      <p className="text-muted-foreground">
        Latency {seconds(m.latency_s)} · First token {seconds(m.first_token_s)} ·
        Cost {cost(m.cost_usd)}
      </p>
      {hits.length > 0 && (
        <p className="text-muted-foreground">
          {hits.length} chunks from {docs.size} document{docs.size === 1 ? "" : "s"} ·{" "}
          {citedCount} cited
        </p>
      )}
      {rounds.map((r, i) => {
        const groups = groupHits(r.hits)
        const cited = groups.filter((g) => g.hits.some((h) => h.cited))
        const rest = groups.filter((g) => !g.hits.some((h) => h.cited))
        const roundDocs = new Set(r.hits.map((h) => h.source).filter(Boolean)).size
        return (
            <div key={i} className="flex flex-col gap-1">
              <div className="font-medium">
                {i + 1}.{" "}
                {r.tool === "answer_from_tables"
                  ? "Spreadsheet question"
                  : "Search"}
                : <span className="font-normal">{r.args.query ?? r.args.question}</span>
                <span className="font-normal text-muted-foreground">
                  {" "}
                  — {r.hits.length} chunks from {roundDocs} document
                  {roundDocs === 1 ? "" : "s"}
                </span>
              </div>
              {cited.map((g) => {
                const source = g.document_id
                  ? turn.sources.find((s) => s.document_id === g.document_id)
                  : undefined
                return (
                  <button
                    key={g.key}
                    type="button"
                    className="flex w-full gap-2 text-left hover:underline disabled:cursor-default disabled:hover:no-underline"
                    title={`reranker score ${topScore(g).toFixed(2)} — click to open the cited page`}
                    disabled={!source}
                    onClick={() => source && onOpenSource?.(source)}
                  >
                    <span>✓</span>
                    <span className="min-w-0 flex-1 truncate">{groupLabel(g)}</span>
                    {g.hits.length > 1 && (
                      <span className="shrink-0 text-muted-foreground">
                        {g.hits.length} chunks
                      </span>
                    )}
                  </button>
                )
              })}
              {rest.length > 0 && (
                <p className="text-muted-foreground">
                  Also retrieved, not cited: {rest.map(groupLabel).join(" · ")} (
                  {rest.reduce((n, g) => n + g.hits.length, 0)} chunks)
                </p>
              )}
              {r.hits
                .filter((h) => h.sql)
                .map((h) => (
                  <details key={h.chunk_id}>
                    <summary className="cursor-pointer text-muted-foreground">
                      Show SQL + result
                    </summary>
                    <pre className="mt-1 overflow-x-auto rounded bg-muted p-2 font-mono whitespace-pre-wrap">
                      {h.sql}
                    </pre>
                  </details>
                ))}
            </div>
        )
      })}
    </>
  )
}
