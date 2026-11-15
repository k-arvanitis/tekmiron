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

  // The parent mounts one viewer per opened source (key), so this runs once per source.
  useEffect(() => {
    fetchFile(source.document_id!).then(setFile)
  }, [source])

  const pageNo = source.locations.find((l) => l.page_no)?.page_no ?? 1
  const boxes = source.locations.filter((l) => l.page_no === pageNo && l.bbox)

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
          onClick={() => downloadBlob(file, source.source)}
        >
          <DownloadIcon data-icon="inline-start" />
          Download original
        </Button>
      )}
      {file && source.source.toLowerCase().endsWith(".pdf") && (
        <PdfPage file={file} pageNo={pageNo} width={760} boxes={boxes} />
      )}
    </>
  )
}
