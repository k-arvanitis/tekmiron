import { keycloak } from "@/lib/auth"

export async function api(path: string, init: RequestInit = {}) {
  await keycloak.updateToken(60)
  const response = await fetch(import.meta.env.VITE_API_URL + path, {
    ...init,
    headers: { ...init.headers, Authorization: `Bearer ${keycloak.token}` },
  })
  if (!response.ok) throw new Error(`${response.status} ${await response.text()}`)
  return response
}

export type User = { user_id: string; username: string; groups: string[]; roles: string[] }
