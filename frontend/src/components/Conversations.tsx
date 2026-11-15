import { useState } from "react"
import { PlusIcon, Trash2Icon } from "lucide-react"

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
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"

export type Conversation = {
  thread_id: string
  title: string
  created_at: string
}

export function Conversations({
  conversations,
  activeId,
  onOpen,
  onNew,
  onChanged,
}: {
  conversations: Conversation[]
  activeId: string
  onOpen: (threadId: string) => void
  onNew: () => void
  onChanged: () => void
}) {
  const [pending, setPending] = useState<Conversation | null>(null)

  async function remove(threadId: string) {
    setPending(null)
    await api(`/v1/conversations/${threadId}`, { method: "DELETE" })
    if (threadId === activeId) onNew()
    onChanged()
  }

  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center justify-between px-2">
        <h2 className="text-xs font-medium text-muted-foreground">
          Conversations
        </h2>
        <Button variant="ghost" size="sm" onClick={onNew}>
          <PlusIcon data-icon="inline-start" />
          New chat
        </Button>
      </div>
      {conversations.map((c) => (
        <div
          key={c.thread_id}
          data-active={c.thread_id === activeId}
          className="group flex items-center rounded-md text-sm hover:bg-muted data-[active=true]:bg-muted"
        >
          <button
            className="min-w-0 flex-1 truncate px-2 py-1.5 text-left"
            onClick={() => onOpen(c.thread_id)}
          >
            {c.title}
          </button>
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label="Delete conversation"
            className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
            onClick={() => setPending(c)}
          >
            <Trash2Icon />
          </Button>
        </div>
      ))}
      <AlertDialog
        open={pending !== null}
        onOpenChange={(open) => !open && setPending(null)}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this conversation?</AlertDialogTitle>
            <AlertDialogDescription>
              "{pending?.title}" and its answers are deleted for good.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() => remove(pending!.thread_id)}
            >
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
