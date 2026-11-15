import type { Turn } from "@/components/ChatPane"

export function DetailsPane({ turn }: { turn?: Turn }) {
  const m = turn?.metrics

  return (
    <aside className="flex w-90 shrink-0 flex-col gap-4 overflow-y-auto border-l bg-sidebar p-4 text-xs">
      <h2 className="text-sm font-medium">Technical details</h2>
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
                      {h.source}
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
    </aside>
  )
}
