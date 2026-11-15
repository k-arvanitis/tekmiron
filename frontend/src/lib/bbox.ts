import type { Location } from "@/lib/stream"

// bbox is in PDF points with the origin at the bottom-left; CSS boxes start at the top-left.
export function highlightBox(bbox: NonNullable<Location["bbox"]>, pageHeight: number, scale: number) {
  return {
    left: bbox.l * scale,
    top: (pageHeight - bbox.t) * scale,
    width: (bbox.r - bbox.l) * scale,
    height: (bbox.t - bbox.b) * scale,
  }
}
