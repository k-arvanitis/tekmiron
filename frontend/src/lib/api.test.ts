import { beforeEach, expect, test, vi } from "vitest"

import { api } from "@/lib/api"
import { keycloak } from "@/lib/auth"

vi.mock("@/lib/auth", () => ({
  keycloak: { token: "t", updateToken: vi.fn(), login: vi.fn() },
}))

const fetchMock = vi.fn()
vi.stubGlobal("fetch", fetchMock)
const reply = (status: number) => new Response("body", { status })

beforeEach(() => vi.resetAllMocks())

test("passes a 200 through with the Bearer token", async () => {
  fetchMock.mockResolvedValueOnce(reply(200))
  const response = await api("/me")
  expect(response.status).toBe(200)
  expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe("Bearer t")
})

test("on 401 refreshes once and retries", async () => {
  fetchMock.mockResolvedValueOnce(reply(401)).mockResolvedValueOnce(reply(200))
  const response = await api("/me")
  expect(response.status).toBe(200)
  expect(fetchMock).toHaveBeenCalledTimes(2)
  expect(keycloak.updateToken).toHaveBeenLastCalledWith(-1)
  expect(keycloak.login).not.toHaveBeenCalled()
})

test("on a second 401 sends the user to login", async () => {
  fetchMock.mockImplementation(async () => reply(401))
  await expect(api("/me")).rejects.toThrow("401")
  expect(fetchMock).toHaveBeenCalledTimes(2)
  expect(keycloak.login).toHaveBeenCalledOnce()
})

test("on 429 throws a readable message", async () => {
  fetchMock.mockResolvedValueOnce(reply(429))
  await expect(api("/me")).rejects.toThrow("Too many requests, wait a minute")
})

test("an API error shows FastAPI's detail sentence, not the JSON", async () => {
  fetchMock.mockResolvedValueOnce(
    new Response('{"detail": "Document already exists."}', { status: 409 })
  )
  await expect(api("/v1/documents")).rejects.toThrow(
    "409 Document already exists."
  )
})
