import { keycloak } from "@/lib/auth"

function send(path: string, init: RequestInit) {
  return fetch(import.meta.env.VITE_API_URL + path, {
    ...init,
    headers: { ...init.headers, Authorization: `Bearer ${keycloak.token}` },
  })
}

export async function api(path: string, init: RequestInit = {}) {
  await keycloak.updateToken(60)
  let response = await send(path, init)
  if (response.status === 401) {
    // The token can be revoked before it expires: force one refresh, then give up and log in.
    await keycloak.updateToken(-1)
    response = await send(path, init)
    if (response.status === 401) keycloak.login()
  }
  if (response.status === 429)
    throw new Error("Too many requests, wait a minute")
  if (!response.ok) {
    // FastAPI errors are {"detail": "..."}: show the sentence, not the JSON.
    const body = await response.text()
    let detail = body
    try {
      detail = JSON.parse(body).detail ?? body
    } catch {
      // not JSON: keep the text
    }
    throw new Error(`${response.status} ${detail}`)
  }
  return response
}

export type User = {
  user_id: string
  username: string
  groups: string[]
  roles: string[]
}

// The file route needs the token, so files are fetched as blobs instead of linked.
// preview: the PDF copy the server makes of Word and PowerPoint files.
export const fetchFile = (documentId: string, preview = false) =>
  api(`/v1/documents/${documentId}/file${preview ? "?preview=true" : ""}`).then(
    (r) => r.blob()
  )

export function downloadBlob(blob: Blob, name: string) {
  const link = document.createElement("a")
  link.href = URL.createObjectURL(blob)
  link.download = name
  link.click()
  URL.revokeObjectURL(link.href)
}

export type Doc = {
  id: string
  name: string
  file_name: string
  doc_type: "document" | "spreadsheet"
  status: "queued" | "processing" | "done" | "failed"
  error: string | null
  issued: string | null
  processing_s: number | null
  created_at: string
  has_file: boolean
  allowed_groups?: string[] | null // admins only
}
