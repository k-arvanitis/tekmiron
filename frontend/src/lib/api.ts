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
  if (response.status === 429) throw new Error("Too many requests, wait a minute")
  if (!response.ok) throw new Error(`${response.status} ${await response.text()}`)
  return response
}

export type User = { user_id: string; username: string; groups: string[]; roles: string[] }
