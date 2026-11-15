import { lazy, Suspense, useEffect, useState } from "react"

import { ChatPane } from "@/components/ChatPane"
import { Conversations, type Conversation } from "@/components/Conversations"
import { DocumentsPane } from "@/components/DocumentsPane"
import { SheetInspector } from "@/components/SheetInspector"
import { UploadDialog } from "@/components/UploadDialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent } from "@/components/ui/dialog"
import { api, type Doc, type User } from "@/lib/api"
import type { Answered } from "@/lib/session"
import { keycloak } from "@/lib/auth"

// Uses pdf.js: loaded on first open, like the citation viewer.
const DocumentInspector = lazy(() => import("@/components/DocumentInspector"))

export function App() {
  const [user, setUser] = useState<User | null>(null)
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [threadId, setThreadId] = useState<string>(() => crypto.randomUUID())
  const [docs, setDocs] = useState<Doc[]>([])
  const [inspected, setInspected] = useState<Doc | null>(null)
  const [session, setSession] = useState<Answered[]>([])

  const loadConversations = () =>
    api("/v1/conversations")
      .then((r) => r.json())
      .then(setConversations)

  const loadDocs = () =>
    api("/v1/documents")
      .then((r) => r.json())
      .then(setDocs)

  // Re-check every 5 s while a document is still being ingested (30 calls/min limit).
  useEffect(() => {
    if (!docs.some((d) => d.status === "queued" || d.status === "processing"))
      return
    const timer = setTimeout(loadDocs, 5000)
    return () => clearTimeout(timer)
  }, [docs])

  useEffect(() => {
    api("/me")
      .then((r) => r.json())
      .then(setUser)
    loadConversations()
    loadDocs()
  }, [])

  const isAdmin = user?.roles.includes("rag-admin") ?? false

  return (
    <div className="flex h-svh flex-col">
      <header className="flex items-center gap-3 border-b bg-sidebar px-4 py-2">
        <h1 className="font-medium">Tekmiron</h1>
        <div className="ml-auto flex items-center gap-2 text-sm">
          {user?.groups.map((g) => (
            <Badge key={g} variant="outline">
              {g}
            </Badge>
          ))}
          {isAdmin && (
            <Badge className="bg-amber-500/15 text-amber-500">rag-admin</Badge>
          )}
          <span className="text-muted-foreground">{user?.username}</span>
          <Button variant="ghost" size="sm" onClick={() => keycloak.logout()}>
            Log out
          </Button>
        </div>
      </header>
      <div className="flex min-h-0 flex-1">
        <aside className="flex w-75 shrink-0 flex-col gap-4 border-r bg-sidebar p-2">
          <div className="min-h-0 flex-1 overflow-y-auto">
            <DocumentsPane
              docs={docs}
              isAdmin={isAdmin}
              onOpen={setInspected}
              onChanged={loadDocs}
            />
          </div>
          {isAdmin && <UploadDialog onUploaded={loadDocs} />}
          <div className="max-h-[40%] overflow-y-auto">
            <Conversations
              conversations={conversations}
              activeId={threadId}
              onOpen={setThreadId}
              onNew={() => setThreadId(crypto.randomUUID())}
              onChanged={loadConversations}
            />
          </div>
        </aside>
        <ChatPane
          key={threadId}
          threadId={threadId}
          existing={conversations.some((c) => c.thread_id === threadId)}
          session={session}
          onAnswered={(answered) => {
            loadConversations()
            if (answered) setSession((s) => [...s, answered])
          }}
        />
      </div>
      <Dialog
        open={inspected !== null}
        onOpenChange={(open) => !open && setInspected(null)}
      >
        <DialogContent className="flex h-[94svh] flex-col sm:max-w-[94vw]">
          {inspected?.doc_type === "spreadsheet" && (
            <SheetInspector key={inspected.id} doc={inspected} />
          )}
          {inspected?.doc_type === "document" && (
            <Suspense>
              <DocumentInspector key={inspected.id} doc={inspected} />
            </Suspense>
          )}
        </DialogContent>
      </Dialog>
    </div>
  )
}

export default App
