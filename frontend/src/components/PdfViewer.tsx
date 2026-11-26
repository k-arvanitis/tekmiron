import { useEffect, useState } from "react"
import { DownloadIcon } from "lucide-react"
import { Document, Page, pdfjs } from "react-pdf"

import { Button } from "@/components/ui/button"
import { DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { downloadBlob, fetchFile } from "@/lib/api"
import { highlightBox } from "@/lib/bbox"
import type { Location, Source } from "@/lib/stream"

pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  "pdfjs-dist/build/pdf.worker.min.mjs",
  import.meta.url
).toString()

// One PDF page at a fixed width, with yellow boxes over the given locations.
export function PdfPage({
  file,
  pageNo,
  width,
  boxes = [],
}: {
  file: Blob
  pageNo: number
  width: number
  boxes?: Location[]
}) {
  const [page, setPage] = useState<{ width: number; height: number } | null>(
    null
  )
  return (
    // react-pdf suspends by default; inside our lazy boundary it never resumed, so use its own loading state.
    <Document file={file} suspense={false}>
      <div className="relative w-fit">
        <Page
          pageNumber={pageNo}
          width={width}
          // draw at up to 2x: sharper on hidpi, but never more (a 3x render of a full page is slow)
          devicePixelRatio={Math.min(2, Math.max(1.5, window.devicePixelRatio))}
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
              // highlighter look: light translucent yellow, no hard outline
              className="absolute rounded-[3px] bg-yellow-300/50 mix-blend-multiply"
              style={highlightBox(l.bbox!, page.height, width / page.width)}
            />
          ))}
      </div>
    </Document>
  )
}

// Opens the cited page of the original file with the cited passage boxed.
// Rendered inside the dialog that ChatPane keeps mounted.
export default function PdfViewer({ source }: { source: Source }) {
  const [file, setFile] = useState<Blob | null>(null)
  const [missing, setMissing] = useState(false)
  const isPdf = source.source.toLowerCase().endsWith(".pdf")

  // The parent mounts one viewer per opened source (key), so this runs once per source.
  // Word and PowerPoint originals are drawn from their PDF copy.
  useEffect(() => {
    fetchFile(source.document_id!, !isPdf)
      .then(setFile)
      .catch(() => setMissing(true))
  }, [source, isPdf])

  const pageNo = source.locations.find((l) => l.page_no)?.page_no ?? 1
  const boxes = source.locations.filter((l) => l.page_no === pageNo && l.bbox)
  const quotes = source.passages.flatMap((p) => p.quotes ?? [])

  return (
    <>
      <DialogHeader>
        <DialogTitle>
          {source.source} · page {pageNo}
        </DialogTitle>
      </DialogHeader>
      <Button
        variant="outline"
        size="sm"
        className="w-fit"
        onClick={() =>
          fetchFile(source.document_id!).then((original) =>
            downloadBlob(original, source.source)
          )
        }
      >
        <DownloadIcon data-icon="inline-start" />
        Download original
      </Button>
      <div className="flex items-start gap-4">
        {file && (
          <PdfPage file={file} pageNo={pageNo} width={780} boxes={boxes} />
        )}
        {missing && (
          <p className="w-[780px] text-sm text-muted-foreground">
            No page view for this file. Download the original to read it.
          </p>
        )}
        <div className="flex min-w-0 flex-1 flex-col gap-2 text-sm">
          <h3 className="text-xs font-medium text-muted-foreground">
            Cited text
          </h3>
          {quotes.map((q, i) => (
            <blockquote
              key={i}
              className="border-l-2 border-yellow-500/60 pl-3 whitespace-pre-line"
            >
              {q}
            </blockquote>
          ))}
        </div>
      </div>
    </>
  )
}
