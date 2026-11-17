import { useEffect, useState } from "react"
import { ChevronLeftIcon, ChevronRightIcon, DownloadIcon } from "lucide-react"

import { Answer } from "@/components/Answer"
import { PdfPage } from "@/components/PdfViewer"
import { Button } from "@/components/ui/button"
import { DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { api, downloadBlob, fetchFile, type Doc } from "@/lib/api"

type Parsed = {
  summary: string
  pages: { page_no: number | null; markdown: string }[]
}

// What ingestion made of a PDF, PPTX or DOCX: the original page next to its parsed markdown.
// The parent mounts one inspector per opened document (key).
export default function DocumentInspector({ doc }: { doc: Doc }) {
  const [parsed, setParsed] = useState<Parsed | null>(null)
  const [file, setFile] = useState<Blob | null>(null)
  const [index, setIndex] = useState(0)

  useEffect(() => {
    api(`/v1/documents/${doc.id}/parsed`)
      .then((r) => r.json())
      .then(setParsed)
    // Word and PowerPoint originals are drawn from their PDF copy.
    if (doc.has_file)
      fetchFile(doc.id, !doc.file_name.toLowerCase().endsWith(".pdf"))
        .then(setFile)
        .catch(() => {}) // no copy: the parsed text still shows
  }, [doc])

  const page = parsed?.pages[index]

  return (
    <>
      <DialogHeader>
        <DialogTitle>{doc.file_name}</DialogTitle>
      </DialogHeader>
      <div className="flex items-center gap-2">
        {doc.has_file && (
          <Button
            variant="outline"
            size="sm"
            onClick={() =>
              fetchFile(doc.id).then((original) =>
                downloadBlob(original, doc.file_name)
              )
            }
          >
            <DownloadIcon data-icon="inline-start" />
            Download original
          </Button>
        )}
        {parsed && parsed.pages.length > 1 && (
          <div className="ml-auto flex items-center gap-2 text-xs">
            <Button
              variant="outline"
              size="icon-sm"
              aria-label="Previous page"
              disabled={index === 0}
              onClick={() => setIndex(index - 1)}
            >
              <ChevronLeftIcon />
            </Button>
            Page {page?.page_no} of {parsed.pages.length}
            <Button
              variant="outline"
              size="icon-sm"
              aria-label="Next page"
              disabled={index === parsed.pages.length - 1}
              onClick={() => setIndex(index + 1)}
            >
              <ChevronRightIcon />
            </Button>
          </div>
        )}
      </div>
      {parsed && (
        <details className="rounded-md border px-3 py-2 text-xs">
          <summary className="cursor-pointer font-medium">Summary</summary>
          <p className="mt-2 leading-relaxed text-muted-foreground">
            {parsed.summary}
          </p>
        </details>
      )}
      <div className="flex min-h-0 flex-1 gap-4 overflow-hidden">
        {file && page?.page_no && (
          <div className="shrink-0 overflow-y-auto">
            <PdfPage file={file} pageNo={page.page_no} width={820} />
          </div>
        )}
        <div className="min-w-0 flex-1 overflow-y-auto rounded-md border p-3 text-xs">
          {page && <Answer text={page.markdown} />}
        </div>
      </div>
    </>
  )
}
