// famidrive-api's /api/v1, typed by hand from its models
// (pkgs/famidrive-api/famidrive_api.py; the console serves the OpenAPI
// spec at /api/v1/openapi.json). The token from pairing is kept in this
// browser's localStorage and sent as a Bearer token: never in a URL.

export type Player = { user: string; name: string }
export type Game = { system: string; name: string }
export type Voice = { running: boolean; shown: boolean }
export type Controller = { name: string; battery: number | null }

export type Status = {
  screen: "off" | "picker" | "session"
  player: Player | null
  inGame: boolean
  game: Game | null
  recording: boolean
  voice: Voice | null
  controllers: Controller[]
}

export type Console = { name: string; api: string; nixos: string }

export type Generation = {
  number: number
  created: number
  nixos: string
  current: boolean
  booted: boolean
}

export type Disk = { name: string; total: number; used: number; free: number }

export type Device = {
  id: string
  name: string
  role: "player" | "admin"
  created: number
  lastSeen: number
  you: boolean
}

export type PairingStarted = { id: string; expiresIn: number }
export type Paired = { token: string; device: Device }

const BASE = "/api/v1"
const TOKEN_KEY = "famidrive.token"

export function token(): string | null {
  return typeof localStorage === "undefined" ? null : localStorage.getItem(TOKEN_KEY)
}

export function setToken(value: string | null): void {
  if (value) localStorage.setItem(TOKEN_KEY, value)
  else localStorage.removeItem(TOKEN_KEY)
}

/** A request the console turned down, with its reason (FastAPI's "detail"). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  const t = token()
  if (t) headers.set("Authorization", `Bearer ${t}`)
  if (init.body) headers.set("Content-Type", "application/json")
  const res = await fetch(BASE + path, { ...init, headers })
  if (res.status === 401) setToken(null)
  if (!res.ok) {
    let message = res.statusText
    try {
      const body: unknown = await res.json()
      if (body && typeof body === "object" && "detail" in body && typeof body.detail === "string") {
        message = body.detail
      }
    } catch {
      // not JSON: keep the status text
    }
    throw new ApiError(res.status, message)
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}

export const api = {
  console: () => call<Console>("/console"),
  status: () => call<Status>("/status"),
  generations: () => call<Generation[]>("/generations"),
  disks: () => call<Disk[]>("/disks"),
  devices: () => call<Device[]>("/devices"),
  unpair: (id: string) => call<void>(`/devices/${encodeURIComponent(id)}`, { method: "DELETE" }),
  startPairing: () => call<PairingStarted>("/pairing", { method: "POST" }),
  finishPairing: (id: string, code: string, name: string) =>
    call<Paired>(`/pairing/${encodeURIComponent(id)}`, {
      method: "POST",
      body: JSON.stringify({ code, name }),
    }),
}

/**
 * /api/v1/events, read with fetch so the token goes in a header
 * (EventSource can't send one). Calls onStatus with each "status" event
 * until the signal aborts; throws when the stream can't be opened.
 */
export async function watchStatus(onStatus: (s: Status) => void, signal: AbortSignal): Promise<void> {
  const headers = new Headers({ Accept: "text/event-stream" })
  const t = token()
  if (t) headers.set("Authorization", `Bearer ${t}`)
  const res = await fetch(`${BASE}/events`, { headers, signal })
  if (res.status === 401) setToken(null)
  if (!res.ok || !res.body) throw new ApiError(res.status, res.statusText)
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buf = ""
  for (;;) {
    const { value, done } = await reader.read()
    if (done) return
    buf += value
    let end: number
    while ((end = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, end)
      buf = buf.slice(end + 2)
      let event = "message"
      const data: string[] = []
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim()
        else if (line.startsWith("data:")) data.push(line.slice(5).trimStart())
      }
      if (event === "status" && data.length) onStatus(JSON.parse(data.join("\n")) as Status)
    }
  }
}
