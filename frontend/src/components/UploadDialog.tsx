import { useState } from "react"
import { UploadIcon } from "lucide-react"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { api } from "@/lib/api"

// Same lists as the API (ACCESS_GROUPS, SUPPORTED_EXTENSIONS); the API checks them again.
const GROUPS = ["/Employees", "/HR"]
const ACCEPT = ".pdf,.doc,.docx,.ppt,.pptx,.xlsx,.xls,.csv"

export function UploadDialog({ onUploaded }: { onUploaded: () => void }) {
  const [open, setOpen] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [groups, setGroups] = useState(GROUPS)
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)

  function reset(next: boolean) {
    setOpen(next)
    setFile(null)
    setGroups(GROUPS)
    setError(null)
  }

  async function upload() {
    const form = new FormData()
    form.append("file", file!)
    form.append("groups", groups.join(","))
    setSending(true)
    setError(null)
    try {
      await api("/v1/documents", { method: "POST", body: form })
      reset(false)
      onUploaded()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSending(false)
    }
  }

  return (
    <>
      <Button variant="outline" size="sm" onClick={() => reset(true)}>
        <UploadIcon data-icon="inline-start" />
        Upload document
      </Button>
      <Dialog open={open} onOpenChange={reset}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Upload a document</DialogTitle>
            <DialogDescription>
              PDF, Word, PowerPoint, Excel or CSV, up to 50 MB. It is searchable
              once processing is done.
            </DialogDescription>
          </DialogHeader>
          <input
            type="file"
            accept={ACCEPT}
            className="text-sm file:mr-3 file:rounded-md file:border file:bg-muted file:px-2 file:py-1 file:text-foreground"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          <fieldset className="flex flex-col gap-1 text-sm">
            <legend className="mb-1 text-xs text-muted-foreground">
              Who can read it
            </legend>
            {GROUPS.map((g) => (
              <label key={g} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={groups.includes(g)}
                  onChange={(e) =>
                    setGroups(
                      e.target.checked
                        ? [...groups, g]
                        : groups.filter((x) => x !== g)
                    )
                  }
                />
                {g}
              </label>
            ))}
          </fieldset>
          {error && (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}
          <DialogFooter>
            <Button
              disabled={!file || groups.length === 0 || sending}
              onClick={upload}
            >
              {sending ? "Uploading..." : "Upload"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
