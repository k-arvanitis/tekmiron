import { useEffect, useState } from "react"

import { ChatPane } from "@/components/ChatPane"
import { Conversations, type Conversation } from "@/components/Conversations"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { api, type User } from "@/lib/api"
import { keycloak } from "@/lib/auth"

export function App() {
  const [user, setUser] = useState<User | null>(null)
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [threadId, setThreadId] = useState<string>(() => crypto.randomUUID())

  const loadConversations = () =>
    api("/v1/conversations")
      .then((r) => r.json())
      .then(setConversations)

  useEffect(() => {
    api("/me")
      .then((r) => r.json())
      .then(setUser)
    loadConversations()
  }, [])

  const isAdmin = user?.roles.includes("rag-admin")

  return (
    <div className="flex h-svh flex-col">
      <header className="flex items-center gap-3 border-b px-4 py-2">
        <h1 className="font-medium">Tekmiron</h1>
        <div className="ml-auto flex items-center gap-2 text-sm">
          {user?.groups.map((g) => (
            <Badge key={g} variant="outline">
              {g}
            </Badge>
          ))}
          {isAdmin && <Badge className="bg-amber-500/15 text-amber-500">rag-admin</Badge>}
          <span className="text-muted-foreground">{user?.username}</span>
          <Button variant="ghost" size="sm" onClick={() => keycloak.logout()}>
            Log out
          </Button>
        </div>
      </header>
      <div className="flex min-h-0 flex-1">
        <aside className="w-75 shrink-0 overflow-y-auto border-r p-2">
          <Conversations
            conversations={conversations}
            activeId={threadId}
            onOpen={setThreadId}
            onNew={() => setThreadId(crypto.randomUUID())}
            onChanged={loadConversations}
          />
        </aside>
        <ChatPane
          key={threadId}
          threadId={threadId}
          existing={conversations.some((c) => c.thread_id === threadId)}
          onAnswered={loadConversations}
        />
      </div>
    </div>
  )
}

export default App
