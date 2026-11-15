import { useEffect, useState } from "react"
import { LoaderIcon, SendIcon, SquareIcon } from "lucide-react"

import { Answer } from "@/components/Answer"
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
import { Textarea } from "@/components/ui/textarea"
import { api } from "@/lib/api"
import { readEvents, type Metrics, type Round, type Source } from "@/lib/stream"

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
  onAnswered,
}: {
  threadId: string
  existing: boolean
  onAnswered: () => void
}) {
  const [turns, setTurns] = useState<Turn[]>([])
  const [draft, setDraft] = useState("")
  const [controller, setController] = useState<AbortController | null>(null)

  // The parent remounts this pane per thread (key), so this runs once per opened chat.
  useEffect(() => {
    if (existing)
      api(`/v1/conversations/${threadId}/messages`)
        .then((r) => r.json())
        .then(setTurns)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  function updateLast(patch: (t: Turn) => Partial<Turn>) {
    setTurns((ts) => [...ts.slice(0, -1), { ...ts[ts.length - 1], ...patch(ts[ts.length - 1]) }])
  }

  async function send() {
    const question = draft.trim()
    if (!question || controller) return
    const ctl = new AbortController()
    setController(ctl)
    setDraft("")
    setTurns((ts) => [...ts, { question, answer: "", sources: [] }])
    try {
      const response = await api("/v1/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: question, thread_id: threadId }),
        signal: ctl.signal,
      })
      await readEvents(response.body!, (e) => {
        if (e.type === "status") updateLast(() => ({ status: e.text }))
        else if (e.type === "token") updateLast((t) => ({ answer: t.answer + e.text }))
        else if (e.type === "reset") updateLast(() => ({ answer: "" }))
        else if (e.type === "final") {
          const { answer, sources, metrics, rounds } = e
          updateLast(() => ({ answer, sources, metrics, rounds, status: undefined }))
        }
        else updateLast(() => ({ error: e.detail, status: undefined }))
      })
      onAnswered()
    } catch (err) {
      updateLast(() => ({ error: ctl.signal.aborted ? "Stopped." : String(err), status: undefined }))
    } finally {
      setController(null)
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <MessageScrollerProvider autoScroll>
        <MessageScroller>
          <MessageScrollerViewport>
            <MessageScrollerContent className="mx-auto w-full max-w-3xl p-4">
              {turns.map((t, i) => (
                <MessageScrollerItem key={i} messageId={String(i)} scrollAnchor>
                  <div className="flex flex-col gap-4">
                    <Message align="end">
                      <MessageContent>
                        <div className="max-w-[80%] self-end rounded-lg bg-muted px-3 py-2 whitespace-pre-wrap">
                          {t.question}
                        </div>
                      </MessageContent>
                    </Message>
                    <Message>
                      <MessageContent>
                        {t.status && !t.answer && (
                          <div className="flex items-center gap-2 text-muted-foreground">
                            <LoaderIcon className="size-4 animate-spin" />
                            {t.status}
                          </div>
                        )}
                        {t.answer && <Answer text={t.answer} />}
                        {t.error && (
                          <Alert variant="destructive">
                            <AlertDescription>{t.error}</AlertDescription>
                          </Alert>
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
        className="mx-auto flex w-full max-w-3xl items-end gap-2 p-4"
        onSubmit={(e) => {
          e.preventDefault()
          send()
        }}
      >
        <Textarea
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
          <Button type="button" variant="secondary" onClick={() => controller.abort()}>
            <SquareIcon data-icon="inline-start" />
            Stop
          </Button>
        ) : (
          <Button type="submit" disabled={!draft.trim()}>
            <SendIcon data-icon="inline-start" />
            Send
          </Button>
        )}
      </form>
    </div>
  )
}
