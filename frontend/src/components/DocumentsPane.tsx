import { useState } from "react"
import { ChevronDownIcon, Trash2Icon } from "lucide-react"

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
  const [sort, setSort] = useState<"oldest" | "newest" | "name">("oldest")
  const shown = (docs ?? [])
    .filter((d) => d.name.toLowerCase().includes(query.toLowerCase()))
    .sort((a, b) =>
      sort === "name"
        ? a.name.localeCompare(b.name)
        : sort === "newest"
          ? b.created_at.localeCompare(a.created_at)
          : a.created_at.localeCompare(b.created_at)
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
      <div className="mb-1 flex gap-1">
        <Input
          value={query}
          placeholder="Search documents..."
          className="h-8 min-w-0 flex-1"
          onChange={(e) => setQuery(e.target.value)}
        />
        <div className="relative w-28 shrink-0">
          <select
            value={sort}
            aria-label="Sort documents"
            className="h-8 w-full appearance-none rounded-lg border bg-background pr-7 pl-2 text-xs"
            onChange={(e) => setSort(e.target.value as typeof sort)}
          >
            <option value="oldest">Oldest first</option>
            <option value="newest">Newest first</option>
            <option value="name">Name A–Z</option>
          </select>
          <ChevronDownIcon className="pointer-events-none absolute top-1/2 right-2 size-3.5 -translate-y-1/2 text-muted-foreground" />
        </div>
      </div>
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
          className="group flex items-center gap-1 rounded-lg border bg-card hover:bg-muted has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring/50"
        >
          <button
            className="flex min-w-0 flex-1 flex-col gap-1 px-2 py-1.5 text-left text-sm outline-none"
            disabled={d.status !== "done"}
            title={d.error ?? undefined}
            onClick={(e) => {
              // a mouse click should not leave a focus ring behind when the dialog closes; keyboard (detail 0) keeps it
              if (e.detail > 0) e.currentTarget.blur()
              onOpen(d)
            }}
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
