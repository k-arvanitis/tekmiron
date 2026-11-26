import { lazy, Suspense, useEffect, useState } from "react"
import { ArrowUpIcon, InfoIcon, LoaderIcon, SquareIcon } from "lucide-react"

import { Answer } from "@/components/Answer"
import { DetailsPane } from "@/components/DetailsPane"
import { Sources } from "@/components/Sources"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Message, MessageContent } from "@/components/ui/message"
import {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerItem,
  MessageScrollerProvider,
  MessageScrollerViewport,
} from "@/components/ui/message-scroller"
import { Dialog, DialogContent } from "@/components/ui/dialog"
import { Textarea } from "@/components/ui/textarea"
import { api } from "@/lib/api"
import type { Answered } from "@/lib/session"
import { readEvents, type Metrics, type Round, type Source } from "@/lib/stream"

// pdf.js is large: load the viewer only when a source is first opened.
const PdfViewer = lazy(() => import("@/components/PdfViewer"))

export type Turn = {
  question: string
  answer: string
  sources: Source[]
  status?: string
  error?: string
  metrics?: Metrics
  rounds?: Round[]
}

export function ChatPane({
  threadId,
  existing,
  session,
  onAnswered,
  onOpenSheet,
}: {
  threadId: string
  existing: boolean
  session: Answered[]
  onAnswered: (answered?: Answered) => void
  onOpenSheet: (documentId: string, sheet: string, rows: number[]) => void
}) {
  const [turns, setTurns] = useState<Turn[]>([])
  const [draft, setDraft] = useState("")
  const [controller, setController] = useState<AbortController | null>(null)
  const [selected, setSelected] = useState<number | null>(null)
  const [opened, setOpened] = useState<Source | null>(null)
  const [detailsOpen, setDetailsOpen] = useState(false)

  // The parent remounts this pane per thread (key), so this runs once per opened chat.
  useEffect(() => {
    if (existing)
      api(`/v1/conversations/${threadId}/messages`)
        .then((r) => r.json())
        .then(setTurns)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  function updateLast(patch: (t: Turn) => Partial<Turn>) {
    setTurns((ts) => [
      ...ts.slice(0, -1),
      { ...ts[ts.length - 1], ...patch(ts[ts.length - 1]) },
    ])
  }

  async function send() {
    const question = draft.trim()
    if (!question || controller) return
    const ctl = new AbortController()
    setController(ctl)
    setDraft("")
    setTurns((ts) => [...ts, { question, answer: "", sources: [] }])
    let answered: Answered | undefined
    try {
      const response = await api("/v1/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: question, thread_id: threadId }),
        signal: ctl.signal,
      })
      await readEvents(response.body!, (e) => {
        if (e.type === "status") updateLast(() => ({ status: e.text }))
        else if (e.type === "token")
          updateLast((t) => ({ answer: t.answer + e.text }))
        else if (e.type === "reset") updateLast(() => ({ answer: "" }))
        else if (e.type === "final") {
          const { answer, sources, metrics, rounds } = e
          answered = { metrics, rounds }
          updateLast(() => ({
            answer,
            sources,
            metrics,
            rounds,
            status: undefined,
          }))
        } else updateLast(() => ({ error: e.detail, status: undefined }))
      })
      onAnswered(answered)
    } catch (err) {
      updateLast(() => ({
        error: ctl.signal.aborted ? "Stopped." : String(err),
        status: undefined,
      }))
    } finally {
      setController(null)
    }
  }

  return (
    <div className="flex min-h-0 flex-1">
      <div className="flex min-h-0 flex-1 flex-col">
        <div className="flex justify-end px-4 pt-2">
          <Button
            variant="ghost"
            size="sm"
            className="text-muted-foreground"
            onClick={() => setDetailsOpen((open) => !open)}
          >
            <InfoIcon data-icon="inline-start" />
            Technical details
          </Button>
        </div>
        <MessageScrollerProvider autoScroll>
          <MessageScroller>
            <MessageScrollerViewport>
              <MessageScrollerContent className="mx-auto w-full max-w-3xl p-4">
                {turns.length === 0 && !existing && (
                  <div className="m-auto flex flex-col items-center gap-1 text-center text-sm text-muted-foreground">
                    <p className="font-medium text-foreground">
                      Ask about your documents
                    </p>
                    <p>
                      Answers cite their sources; click one to see the passage
                      on the page.
                    </p>
                  </div>
                )}
                {turns.map((t, i) => (
                  <MessageScrollerItem
                    key={i}
                    messageId={String(i)}
                    scrollAnchor
                  >
                    <div className="flex flex-col gap-4">
                      <Message align="end">
                        <MessageContent>
                          <div className="max-w-[80%] self-end rounded-lg bg-muted px-3 py-2 whitespace-pre-wrap">
                            {t.question}
                          </div>
                        </MessageContent>
                      </Message>
                      <Message
                        data-selected={
                          detailsOpen && i === (selected ?? turns.length - 1)
                        }
                        className={
                          t.answer || t.error
                            ? "rounded-xl border border-border bg-card p-4 data-[selected=true]:border-foreground/30"
                            : "px-1"
                        }
                        onClick={() => setSelected(i)}
                      >
                        <MessageContent>
                          {t.status && !t.answer && (
                            <div className="flex items-center gap-2 text-muted-foreground">
                              <LoaderIcon className="size-4 animate-spin" />
                              {t.status}
                            </div>
                          )}
                          {t.answer && (
                            <Answer
                              text={t.answer}
                              onCite={(n) => {
                                const source = t.sources.find(
                                  (s) => s.citation_id === n
                                )
                                if (source?.document_id) setOpened(source)
                              }}
                            />
                          )}
                          <Sources
                            sources={t.sources}
                            rounds={t.rounds}
                            onOpen={setOpened}
                            onOpenSheet={onOpenSheet}
                          />
                          {t.error && (
                            <Alert variant="destructive">
                              <AlertDescription>{t.error}</AlertDescription>
                            </Alert>
                          )}
                          {t.metrics && (
                            <Button
                              variant="ghost"
                              size="sm"
                              className="w-fit text-muted-foreground"
                              onClick={() => {
                                setSelected(i)
                                setDetailsOpen(true)
                              }}
                            >
                              <InfoIcon data-icon="inline-start" />
                              Technical details
                            </Button>
                          )}
                        </MessageContent>
                      </Message>
                    </div>
                  </MessageScrollerItem>
                ))}
              </MessageScrollerContent>
            </MessageScrollerViewport>
            <MessageScrollerButton />
          </MessageScroller>
        </MessageScrollerProvider>
        <form
          className="relative mx-auto w-full max-w-3xl p-4"
          onSubmit={(e) => {
            e.preventDefault()
            send()
          }}
        >
          <Textarea
            className="max-h-60 min-h-12 resize-none py-3 pr-14"
            value={draft}
            maxLength={2000}
            placeholder="Ask about your documents..."
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault()
                send()
              }
            }}
          />
          {controller ? (
            <Button
              type="button"
              size="icon"
              variant="secondary"
              aria-label="Stop"
              className="absolute right-6 bottom-6"
              onClick={() => controller.abort()}
            >
              <SquareIcon />
            </Button>
          ) : (
            <Button
              type="submit"
              size="icon"
              aria-label="Send"
              className="absolute right-6 bottom-6"
              disabled={!draft.trim()}
            >
              <ArrowUpIcon />
            </Button>
          )}
        </form>
      </div>
      {detailsOpen && (
        <DetailsPane
          turn={turns[selected ?? turns.length - 1]}
          session={session}
          onClose={() => setDetailsOpen(false)}
          onOpenSource={(s) => setOpened(s)}
        />
      )}
      {/* The dialog stays mounted so it animates open and closed; only its contents load lazily. */}
      <Dialog
        open={opened !== null}
        onOpenChange={(open) => !open && setOpened(null)}
      >
        <DialogContent className="max-h-[92svh] overflow-y-auto sm:max-w-[min(1240px,94vw)]">
          {opened && (
            <Suspense>
              <PdfViewer key={opened.passages[0]?.chunk_id} source={opened} />
            </Suspense>
          )}
        </DialogContent>
      </Dialog>
    </div>
  )
}
