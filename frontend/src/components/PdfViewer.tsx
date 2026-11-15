import { useEffect, useState } from "react"
import { DownloadIcon } from "lucide-react"
import { Document, Page, pdfjs } from "react-pdf"

import { Button } from "@/components/ui/button"
import { DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { api } from "@/lib/api"
import { highlightBox } from "@/lib/bbox"
import type { Source } from "@/lib/stream"

pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  "pdfjs-dist/build/pdf.worker.min.mjs",
  import.meta.url
).toString()

const WIDTH = 760

// Opens the cited page of the original file with the cited passage boxed.
// Rendered inside the dialog that ChatPane keeps mounted.
export default function PdfViewer({ source }: { source: Source }) {
  const [file, setFile] = useState<Blob | null>(null)
  const [page, setPage] = useState<{ width: number; height: number } | null>(
    null
  )

  // The parent mounts one viewer per opened source (key), so this runs once per source.
  useEffect(() => {
    // The file route needs the token, so fetch it as a blob instead of linking to it.
    api(`/v1/documents/${source.document_id}/file`)
      .then((r) => r.blob())
      .then(setFile)
  }, [source])

  const pageNo = source.locations.find((l) => l.page_no)?.page_no ?? 1
  const boxes = source.locations.filter((l) => l.page_no === pageNo && l.bbox)
  const isPdf = source.source.toLowerCase().endsWith(".pdf")

  function download() {
    const link = document.createElement("a")
    link.href = URL.createObjectURL(file!)
    link.download = source.source
    link.click()
    URL.revokeObjectURL(link.href)
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>
          {source.source} · page {pageNo}
        </DialogTitle>
      </DialogHeader>
      {file && (
        <Button
          variant="outline"
          size="sm"
          className="w-fit"
          onClick={download}
        >
          <DownloadIcon data-icon="inline-start" />
          Download original
        </Button>
      )}
      {/* react-pdf suspends by default; inside this lazy boundary it never resumed, so use its own loading state. */}
      {file && isPdf && (
        <Document file={file} suspense={false}>
          <div className="relative w-fit">
            <Page
              pageNumber={pageNo}
              width={WIDTH}
              renderTextLayer={false}
              renderAnnotationLayer={false}
              onLoadSuccess={(p) =>
                setPage({ width: p.originalWidth, height: p.originalHeight })
              }
            />
            {page &&
              boxes.map((l, i) => (
                <div
                  key={i}
                  className="absolute rounded-sm border-2 border-yellow-400 bg-yellow-300/25"
                  style={highlightBox(l.bbox!, page.height, WIDTH / page.width)}
                />
              ))}
          </div>
        </Document>
      )}
    </>
  )
}
