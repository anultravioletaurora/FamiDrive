import { useEffect, useState } from "react"
import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { BatteryLow, BatteryMedium, BatteryFull, Circle, Gamepad2, Headphones, Tv } from "lucide-react"
import { ApiError, api, watchStatus, type Status } from "@/lib/api"
import { needsPairing } from "@/lib/guard"
import { useApi } from "@/lib/use-api"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"

export const Route = createFileRoute("/")({
  beforeLoad: needsPairing,
  component: Home,
})

/** The status, live: /events, and again a few seconds after it drops. */
function useLiveStatus() {
  const navigate = useNavigate()
  const [status, setStatus] = useState<Status | null>(null)
  const [live, setLive] = useState(false)
  useEffect(() => {
    const stop = new AbortController()
    let retry: ReturnType<typeof setTimeout> | undefined
    const connect = () => {
      watchStatus((s) => {
        setStatus(s)
        setLive(true)
      }, stop.signal)
        .catch((e: unknown) => {
          if (e instanceof ApiError && e.status === 401) void navigate({ to: "/pair" })
        })
        .finally(() => {
          setLive(false)
          if (!stop.signal.aborted) retry = setTimeout(connect, 3000)
        })
    }
    connect()
    return () => {
      stop.abort()
      clearTimeout(retry)
    }
  }, [navigate])
  return { status, live }
}

function Home() {
  const { data: console_ } = useApi(api.console)
  const { status, live } = useLiveStatus()
  return (
    <div className="space-y-4">
      <header className="flex items-baseline justify-between">
        <h1 className="text-2xl font-semibold">{console_?.name ?? "FamiDrive"}</h1>
        <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <Circle className={live ? "size-2 fill-green-500 text-green-500" : "size-2"} />
          {live ? "Live" : "Connecting"}
        </span>
      </header>
      {status ? <OnTheTv status={status} /> : <Skeleton className="h-36 w-full" />}
      {status && <Controllers status={status} />}
    </div>
  )
}

function OnTheTv({ status }: { status: Status }) {
  const { screen, player, game, inGame, recording, voice } = status
  const title =
    screen === "off" ? "Nothing on the TV" : screen === "picker" ? "Who's playing?" : (player?.name ?? "Someone")
  const detail =
    screen === "off"
      ? "The console's session isn't running."
      : screen === "picker"
        ? "The TV is waiting for someone to pick their name."
        : game
          ? `Playing ${game.name}`
          : inGame
            ? "Playing a game"
            : "In the menu"
  return (
    <Card>
      <CardHeader>
        <CardDescription className="flex items-center gap-2">
          <Tv className="size-4" /> On the TV
        </CardDescription>
        <CardTitle className="text-xl">{title}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-muted-foreground">{detail}</p>
        <div className="flex flex-wrap gap-2">
          {game && <Badge variant="secondary">{game.system}</Badge>}
          {recording && <Badge variant="destructive">Recording</Badge>}
          {voice?.running && (
            <Badge variant="outline" className="gap-1">
              <Headphones className="size-3" />
              {voice.shown ? "Discord on screen" : "Discord running"}
            </Badge>
          )}
        </div>
      </CardContent>
    </Card>
  )
}

function Battery({ percent }: { percent: number }) {
  const Icon = percent <= 20 ? BatteryLow : percent <= 60 ? BatteryMedium : BatteryFull
  return (
    <span className={percent <= 20 ? "flex items-center gap-1 text-destructive" : "flex items-center gap-1"}>
      <Icon className="size-4" />
      {percent}%
    </span>
  )
}

function Controllers({ status }: { status: Status }) {
  return (
    <Card>
      <CardHeader>
        <CardDescription className="flex items-center gap-2">
          <Gamepad2 className="size-4" /> Controllers
        </CardDescription>
      </CardHeader>
      <CardContent>
        {status.controllers.length === 0 ? (
          <p className="text-muted-foreground">None connected.</p>
        ) : (
          <ul className="divide-y">
            {status.controllers.map((c, i) => (
              <li key={`${c.name}-${i}`} className="flex items-center justify-between py-2">
                <span>{c.name}</span>
                {c.battery !== null && <Battery percent={c.battery} />}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}
