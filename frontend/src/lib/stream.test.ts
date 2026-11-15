import { expect, test } from "vitest"

import { readEvents, type ChatEvent } from "@/lib/stream"

// Event lines as the API sends them (one per `data:` block, blank line between).
const lines = [
  'data: {"type": "status", "text": "Searching documents..."}\n\n',
  'data: {"type": "token", "text": "The total is "}\n\n',
  'data: {"type": "reset"}\n\n',
  'data: {"type": "token", "text": "\\u00a312,300.00 [1]"}\n\n',
  'data: {"type": "final", "answer": "The total is \\u00a312,300.00 [1].", "sources": [], "metrics": {"latency_s": 8.91, "first_token_s": 4.2, "cost_usd": 0.0024}, "rounds": []}\n\n',
]

function streamOf(chunks: string[]) {
  const bytes = new TextEncoder()
  return new ReadableStream<Uint8Array>({
    start(controller) {
      chunks.forEach((c) => controller.enqueue(bytes.encode(c)))
      controller.close()
    },
  })
}

async function collect(chunks: string[]) {
  const events: ChatEvent[] = []
  await readEvents(streamOf(chunks), (e) => events.push(e))
  return events
}

test("parses whole events in order", async () => {
  const events = await collect(lines)
  expect(events.map((e) => e.type)).toEqual(["status", "token", "reset", "token", "final"])
  expect(events[3]).toEqual({ type: "token", text: "£12,300.00 [1]" })
})

test("joins an event split across chunks, even mid-character", async () => {
  const all = new TextEncoder().encode(lines.join(""))
  const cut = all.indexOf(0xa3) // second byte of "£" in the final event
  const parts = [all.slice(0, 7), all.slice(7, cut), all.slice(cut)]
  const events: ChatEvent[] = []
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      parts.forEach((p) => c.enqueue(p))
      c.close()
    },
  })
  await readEvents(body, (e) => events.push(e))
  expect(events).toEqual(await collect(lines))
})

test("passes an error event through", async () => {
  const events = await collect(['data: {"type": "error", "detail": "Could not generate a validated answer"}\n\n'])
  expect(events).toEqual([{ type: "error", detail: "Could not generate a validated answer" }])
})
