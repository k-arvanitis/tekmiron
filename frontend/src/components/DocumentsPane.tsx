import { useState } from "react"
import { Trash2Icon } from "lucide-react"

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { api, type Doc } from "@/lib/api"

const STATUS_DOT = {
  done: "bg-emerald-500",
  failed: "bg-destructive",
  queued: "bg-muted-foreground animate-pulse",
  processing: "bg-muted-foreground animate-pulse",
}

export function DocumentsPane({
  docs,
  isAdmin,
  onOpen,
  onChanged,
  onError,
}: {
  docs: Doc[] | null // null while loading
  isAdmin: boolean
  onOpen: (doc: Doc) => void
  onChanged: () => void
  onError: (message: string) => void
}) {
  const [query, setQuery] = useState("")
  const [pending, setPending] = useState<Doc | null>(null)
  const shown = (docs ?? []).filter((d) =>
    d.name.toLowerCase().includes(query.toLowerCase())
  )

  async function remove(doc: Doc) {
    setPending(null)
    await api(`/v1/documents/${doc.id}`, { method: "DELETE" })
      .catch((e: Error) =>
        onError(`Could not delete ${doc.name}: ${e.message}`)
      )
      .finally(onChanged) // refresh either way: the list may be stale
  }

  return (
    <div className="flex flex-col gap-1">
      <h2 className="px-2 text-xs font-medium text-muted-foreground">
        Knowledge base{docs && ` · ${docs.length}`}
      </h2>
      <Input
        value={query}
        placeholder="Search documents..."
        className="mb-1 h-8"
        onChange={(e) => setQuery(e.target.value)}
      />
      {!docs &&
        [1, 2, 3, 4].map((i) => (
          <Skeleton key={i} className="h-12 rounded-lg" />
        ))}
      {docs && shown.length === 0 && (
        <p className="px-2 py-1 text-xs text-muted-foreground">
          {docs.length ? "No documents match." : "No documents yet."}
        </p>
      )}
      {shown.map((d) => (
        <div
          key={d.id}
          className="group flex items-center gap-1 rounded-lg border bg-card hover:bg-muted"
        >
          <button
            className="flex min-w-0 flex-1 flex-col gap-1 px-2 py-1.5 text-left text-sm"
            disabled={d.status !== "done"}
            title={d.error ?? undefined}
            onClick={() => onOpen(d)}
          >
            <span className="truncate">{d.name}</span>
            {d.error && (
              <span className="line-clamp-2 text-xs text-destructive">
                {d.error}
              </span>
            )}
            <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <span
                className={`size-1.5 rounded-full ${STATUS_DOT[d.status]}`}
              />
              {d.status}
              {d.status === "done" &&
                d.processing_s != null &&
                ` · ${Math.round(d.processing_s)} s`}
              <Badge variant="outline" className="h-4 px-1 text-[10px]">
                {d.file_name.split(".").pop()?.toUpperCase()}
              </Badge>
              {isAdmin && d.allowed_groups?.join() === "/HR" && (
                <Badge className="h-4 bg-amber-500/15 px-1 text-[10px] text-amber-500">
                  HR only
                </Badge>
              )}
            </span>
          </button>
          {isAdmin && (
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label={`Delete ${d.name}`}
              className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
              onClick={() => setPending(d)}
            >
              <Trash2Icon />
            </Button>
          )}
        </div>
      ))}
      <AlertDialog
        open={pending !== null}
        onOpenChange={(open) => !open && setPending(null)}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this document?</AlertDialogTitle>
            <AlertDialogDescription>
              "{pending?.name}" is removed from search, and its original and
              processed files are deleted. This cannot be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() => remove(pending!)}
            >
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
