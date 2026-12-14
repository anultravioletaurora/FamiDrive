import { useState, type FormEvent } from "react"
import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { Tv } from "lucide-react"
import { api, setToken, type PairingStarted } from "@/lib/api"
import { useApi } from "@/lib/use-api"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

export const Route = createFileRoute("/pair")({
  component: Pair,
})

/** A guess at a name for this device, which the player can change. */
function deviceName(): string {
  const ua = navigator.userAgent
  if (/iPhone/.test(ua)) return "iPhone"
  if (/iPad/.test(ua)) return "iPad"
  if (/Android/.test(ua)) return "Android phone"
  if (/Mac/.test(ua)) return "Mac"
  if (/Windows/.test(ua)) return "Windows PC"
  return "Browser"
}

function Pair() {
  const navigate = useNavigate()
  const { data: console_ } = useApi(api.console)
  const [pairing, setPairing] = useState<PairingStarted | null>(null)
  const [code, setCode] = useState("")
  const [name, setName] = useState(deviceName)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const start = async () => {
    setBusy(true)
    setError(null)
    try {
      setPairing(await api.startPairing())
      setCode("")
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const finish = async (e: FormEvent) => {
    e.preventDefault()
    if (!pairing) return
    setBusy(true)
    setError(null)
    try {
      const paired = await api.finishPairing(pairing.id, code, name.trim())
      setToken(paired.token)
      await navigate({ to: "/" })
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-[70dvh] flex-col justify-center">
      <Card>
        <CardHeader>
          <CardTitle className="text-2xl">Pair with {console_?.name ?? "your console"}</CardTitle>
          <CardDescription>
            The console shows a code on the TV. Entering it here proves you're in the room.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {!pairing ? (
            <Button className="w-full" size="lg" onClick={start} disabled={busy}>
              <Tv /> Show a code on the TV
            </Button>
          ) : (
            <form onSubmit={finish} className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="code">Code on the TV</Label>
                <Input
                  id="code"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  autoFocus
                  placeholder="123 456"
                  className="h-12 text-center text-2xl tracking-widest"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="name">Name for this device</Label>
                <Input id="name" maxLength={60} value={name} onChange={(e) => setName(e.target.value)} />
              </div>
              <Button type="submit" className="w-full" size="lg" disabled={busy || code.replace(/\D/g, "").length !== 6 || !name.trim()}>
                Pair
              </Button>
              <Button type="button" variant="ghost" className="w-full" onClick={start} disabled={busy}>
                Show a new code
              </Button>
            </form>
          )}
          {error && <p className="mt-4 text-sm text-destructive">{error}</p>}
        </CardContent>
      </Card>
    </div>
  )
}
