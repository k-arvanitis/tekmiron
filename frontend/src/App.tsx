import { ActivityIcon, MoonIcon, SunIcon } from "lucide-react"
import { lazy, Suspense, useEffect, useState } from "react"

import { AdminDialog } from "@/components/AdminDialog"
import { ChatPane } from "@/components/ChatPane"
import { Conversations, type Conversation } from "@/components/Conversations"
import { DocumentsPane } from "@/components/DocumentsPane"
import { SheetInspector } from "@/components/SheetInspector"
import { UploadDialog } from "@/components/UploadDialog"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { useTheme } from "@/components/theme-provider"
import { Dialog, DialogContent } from "@/components/ui/dialog"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api, type Doc, type User } from "@/lib/api"
import type { Answered } from "@/lib/session"
import { keycloak } from "@/lib/auth"

// Uses pdf.js: loaded on first open, like the citation viewer.
const DocumentInspector = lazy(() => import("@/components/DocumentInspector"))

export function App() {
  const [user, setUser] = useState<User | null>(null)
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [threadId, setThreadId] = useState<string>(() => crypto.randomUUID())
  const [docs, setDocs] = useState<Doc[] | null>(null) // null until loaded
  const [inspected, setInspected] = useState<Doc | null>(null)
  // set when a spreadsheet is opened from a citation: the sheet and the rows to highlight
  const [focus, setFocus] = useState<{ sheet: string; rows: number[] } | null>(
    null
  )
  const [session, setSession] = useState<Answered[]>([])
  const [error, setError] = useState<string | null>(null)
  const [adminOpen, setAdminOpen] = useState(false)
  const fail = (e: Error) => setError(`Could not load: ${e.message}`)

  const loadConversations = () =>
    api("/v1/conversations")
      .then((r) => r.json())
      .then(setConversations)
      .catch(fail)

  const loadDocs = () =>
    api("/v1/documents")
      .then((r) => r.json())
      .then(setDocs)
      .catch(fail)

  // Re-check every 5 s while a document is still being ingested (30 calls/min limit).
  useEffect(() => {
    if (!docs?.some((d) => d.status === "queued" || d.status === "processing"))
      return
    const timer = setTimeout(loadDocs, 5000)
    return () => clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- runs when the list changes, not the loader
  }, [docs])

  useEffect(() => {
    api("/me")
      .then((r) => r.json())
      .then(setUser)
      .catch(fail)
    loadConversations()
    loadDocs()
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, on mount
  }, [])

  // Warm the lazy PDF chunks (pdf.js is ~650 kB) shortly after load, so the first
  // click on a document does not wait for the chunk download. Same specifiers as
  // the lazy() calls, so the browser cache is reused.
  useEffect(() => {
    const t = setTimeout(() => {
      void import("@/components/DocumentInspector")
      void import("@/components/PdfViewer")
    }, 1500)
    return () => clearTimeout(t)
  }, [])

  const isAdmin = user?.roles.includes("rag-admin") ?? false
  const { theme, setTheme } = useTheme()
  const dark =
    theme === "dark" ||
    (theme === "system" && matchMedia("(prefers-color-scheme: dark)").matches)

  return (
    <div className="flex h-svh flex-col">
      <header className="flex items-center gap-3 border-b bg-sidebar px-4 py-2">
        <h1 className="font-medium">Tekmiron</h1>
        <div className="ml-auto flex items-center gap-2 text-sm">
          {user?.groups.map((g) => (
            <Badge
              key={g}
              variant="outline"
              title={`Your group: you can read documents shared with ${g.replace("/", "")}`}
            >
              {g.replace("/", "")}
            </Badge>
          ))}
          {isAdmin && (
            <Badge
              className="bg-amber-500/15 text-amber-500"
              title="Admin role (rag-admin): upload and delete documents, open Observability"
            >
              Admin
            </Badge>
          )}
          {isAdmin && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setAdminOpen(true)}
            >
              <ActivityIcon data-icon="inline-start" />
              Observability
            </Button>
          )}
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label="Switch between light and dark mode"
            onClick={() => setTheme(dark ? "light" : "dark")}
          >
            {dark ? <SunIcon /> : <MoonIcon />}
          </Button>
          <span className="text-muted-foreground">{user?.username}</span>
          <Button variant="ghost" size="sm" onClick={() => keycloak.logout()}>
            Log out
          </Button>
        </div>
      </header>
      {error && (
        <Alert
          variant="destructive"
          className="rounded-none border-x-0 border-t-0"
        >
          <AlertDescription className="flex items-center gap-2">
            {error}
            <Button
              variant="ghost"
              size="sm"
              className="ml-auto"
              onClick={() => setError(null)}
            >
              Dismiss
            </Button>
          </AlertDescription>
        </Alert>
      )}
      <div className="flex min-h-0 flex-1">
        <aside className="flex w-90 shrink-0 flex-col border-r bg-sidebar p-2">
          <Tabs defaultValue="docs" className="min-h-0 flex-1">
            <TabsList className="w-full">
              <TabsTrigger value="docs">Documents</TabsTrigger>
              <TabsTrigger value="chats">Chats</TabsTrigger>
            </TabsList>
            <TabsContent value="chats" className="min-h-0 overflow-y-auto">
              <Conversations
                conversations={conversations}
                activeId={threadId}
                onOpen={setThreadId}
                onNew={() => setThreadId(crypto.randomUUID())}
                onChanged={loadConversations}
                onError={setError}
              />
            </TabsContent>
            <TabsContent value="docs" className="flex min-h-0 flex-col gap-2">
              <div className="min-h-0 flex-1 overflow-y-auto">
                <DocumentsPane
                  docs={docs}
                  isAdmin={isAdmin}
                  onOpen={(doc) => {
                    setFocus(null)
                    setInspected(doc)
                  }}
                  onChanged={loadDocs}
                  onError={setError}
                />
              </div>
              {isAdmin && <UploadDialog onUploaded={loadDocs} />}
            </TabsContent>
          </Tabs>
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
          onOpenSheet={(documentId, sheet, rows) => {
            const doc = docs?.find((d) => d.id === documentId)
            if (!doc) return
            setFocus({ sheet, rows })
            setInspected(doc)
          }}
        />
      </div>
      {isAdmin && <AdminDialog open={adminOpen} onOpenChange={setAdminOpen} />}
      <Dialog
        open={inspected !== null}
        onOpenChange={(open) => !open && setInspected(null)}
      >
        <DialogContent className="flex h-[94svh] flex-col sm:max-w-[94vw]">
          {inspected?.doc_type === "spreadsheet" && (
            <SheetInspector
              key={`${inspected.id}-${focus?.sheet}-${focus?.rows[0]}`}
              doc={inspected}
              focus={focus}
            />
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
