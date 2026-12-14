import { useCallback, useEffect, useState } from "react"
import { useNavigate } from "@tanstack/react-router"
import { ApiError } from "@/lib/api"

/** Load something from the console; back to pairing if the token's gone. */
export function useApi<T>(load: () => Promise<T>) {
  const navigate = useNavigate()
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const reload = useCallback(() => {
    load().then(
      (d) => {
        setData(d)
        setError(null)
      },
      (e: unknown) => {
        if (e instanceof ApiError && e.status === 401) void navigate({ to: "/pair" })
        else setError(e instanceof Error ? e.message : String(e))
      },
    )
  }, [load, navigate])
  useEffect(reload, [reload])
  return { data, error, reload }
}

/** "3 minutes ago", for a time in seconds since 1970. */
export function ago(seconds: number): string {
  const s = Math.max(0, Date.now() / 1000 - seconds)
  const units: [number, Intl.RelativeTimeFormatUnit][] = [
    [60, "second"],
    [60, "minute"],
    [24, "hour"],
    [30, "day"],
    [12, "month"],
    [Infinity, "year"],
  ]
  let n = s
  for (const [size, unit] of units) {
    if (n < size) return new Intl.RelativeTimeFormat(undefined, { numeric: "auto" }).format(-Math.round(n), unit)
    n /= size
  }
  return ""
}
