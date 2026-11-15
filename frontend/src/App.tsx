import { useEffect, useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { api, type User } from "@/lib/api"
import { keycloak } from "@/lib/auth"

export function App() {
  const [user, setUser] = useState<User | null>(null)

  useEffect(() => {
    api("/me")
      .then((r) => r.json())
      .then(setUser)
  }, [])

  const isAdmin = user?.roles.includes("rag-admin")

  return (
    <div className="flex min-h-svh flex-col">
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
    </div>
  )
}

export default App
