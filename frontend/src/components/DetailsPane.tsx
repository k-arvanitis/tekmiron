import { XIcon } from "lucide-react"

import type { Turn } from "@/components/ChatPane"
import { Button } from "@/components/ui/button"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { sessionTotals, type Answered } from "@/lib/session"

export function DetailsPane({
  turn,
  session,
  onClose,
}: {
  turn?: Turn
  session: Answered[]
  onClose: () => void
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
          <Details turn={turn} />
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

function Details({ turn }: { turn?: Turn }) {
  const m = turn?.metrics

  return (
    <>
      {!m ? (
        <p className="text-muted-foreground">
          Details are shown for answers given in this session. Click an answer
          to select it.
        </p>
      ) : (
        <>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
            <dt className="text-muted-foreground">Latency</dt>
            <dd>{m.latency_s.toFixed(1)} s</dd>
            <dt className="text-muted-foreground">First token</dt>
            <dd>
              {m.first_token_s != null
                ? `${m.first_token_s.toFixed(1)} s`
                : "–"}
            </dd>
            <dt className="text-muted-foreground">Cost</dt>
            <dd>{m.cost_usd != null ? `$${m.cost_usd.toFixed(4)}` : "–"}</dd>
          </dl>
          {turn.rounds?.map((r, i) => (
            <div key={i} className="flex flex-col gap-1">
              <div className="font-medium">
                {i + 1}.{" "}
                {r.tool === "answer_from_tables"
                  ? "Spreadsheet question"
                  : "Search"}
                :{" "}
                <span className="font-normal">
                  {r.args.query ?? r.args.question}
                </span>
              </div>
              {r.hits.map((h) => (
                <div key={h.chunk_id} className="flex flex-col gap-1">
                  <div className="flex gap-2">
                    <span
                      className={
                        h.cited ? "text-foreground" : "text-muted-foreground"
                      }
                    >
                      {h.cited ? "✓" : "–"}
                    </span>
                    <span className="min-w-0 flex-1 truncate">
                      {h.source ?? "Spreadsheet query (no sheet)"}
                      {h.page_no && ` · p.${h.page_no}`}
                    </span>
                    {h.score != null && (
                      <span className="font-mono text-muted-foreground">
                        {h.score.toFixed(2)}
                      </span>
                    )}
                  </div>
                  {h.sql && (
                    <pre className="overflow-x-auto rounded bg-muted p-2 font-mono whitespace-pre-wrap">
                      {h.sql}
                    </pre>
                  )}
                </div>
              ))}
            </div>
          ))}
        </>
      )}
    </>
  )
}
