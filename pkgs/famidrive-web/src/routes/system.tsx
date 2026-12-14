import { createFileRoute } from "@tanstack/react-router"
import { HardDrive } from "lucide-react"
import { api, type Disk } from "@/lib/api"
import { needsPairing } from "@/lib/guard"
import { ago, useApi } from "@/lib/use-api"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

export const Route = createFileRoute("/system")({
  beforeLoad: needsPairing,
  component: System,
})

function System() {
  const { data: console_ } = useApi(api.console)
  const { data, error } = useApi(api.generations)
  const { data: disks, error: diskError } = useApi(api.disks)
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">System</h1>
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <HardDrive className="size-4" /> Storage
          </CardTitle>
        </CardHeader>
        <CardContent>
          {diskError && <p className="text-sm text-destructive">{diskError}</p>}
          {!disks ? (
            <Skeleton className="h-16 w-full" />
          ) : (
            <ul className="space-y-5">
              {disks.map((d) => (
                <DiskBar key={d.name} disk={d} />
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Updates</CardTitle>
          <CardDescription>
            Each update is a generation, and each one is in the boot menu, so the console can go back to one
            {console_?.nixos ? `. Running NixOS ${console_.nixos}.` : "."}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {error && <p className="text-sm text-destructive">{error}</p>}
          {!data ? (
            <Skeleton className="h-32 w-full" />
          ) : data.length === 0 ? (
            <p className="text-muted-foreground">No generations found.</p>
          ) : (
            <ul className="divide-y">
              {data.map((g) => (
                <li key={g.number} className="flex items-center justify-between gap-3 py-3">
                  <div>
                    <p className="font-medium">Generation {g.number}</p>
                    <p className="text-sm text-muted-foreground">
                      {ago(g.created)}
                      {g.nixos && ` · NixOS ${g.nixos}`}
                    </p>
                  </div>
                  <div className="flex gap-1.5">
                    {g.current && <Badge>Current</Badge>}
                    {g.booted && !g.current && <Badge variant="secondary">Running</Badge>}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

/** 1.2 TB, in the units a phone's own storage screen uses. */
function size(bytes: number): string {
  const units = ["B", "KB", "MB", "GB", "TB", "PB"]
  let n = bytes
  let i = 0
  while (n >= 1000 && i < units.length - 1) {
    n /= 1000
    i++
  }
  return `${n >= 100 || i === 0 ? Math.round(n) : n.toFixed(1)} ${units[i]}`
}

function DiskBar({ disk }: { disk: Disk }) {
  const percent = disk.total ? Math.round((disk.used / disk.total) * 100) : 0
  const full = percent >= 90
  return (
    <li className="space-y-2">
      <div className="flex items-baseline justify-between gap-3">
        <span className="font-medium">{disk.name}</span>
        <span className={cn("text-sm text-muted-foreground", full && "text-destructive")}>
          {size(disk.free)} free
        </span>
      </div>
      <Progress
        value={percent}
        aria-label={`${disk.name}: ${percent}% used`}
        className={cn("h-3", full && "[&>[data-slot=progress-indicator]]:bg-destructive")}
      />
      <p className="text-xs text-muted-foreground">
        {size(disk.used)} of {size(disk.total)} used · {percent}%
      </p>
    </li>
  )
}
