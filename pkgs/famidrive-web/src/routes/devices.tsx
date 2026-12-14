import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { api, setToken, type Device } from "@/lib/api"
import { needsPairing } from "@/lib/guard"
import { ago, useApi } from "@/lib/use-api"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"

export const Route = createFileRoute("/devices")({
  beforeLoad: needsPairing,
  component: Devices,
})

function Devices() {
  const navigate = useNavigate()
  const { data, error, reload } = useApi(api.devices)

  const unpair = async (d: Device) => {
    await api.unpair(d.id)
    if (d.you) {
      setToken(null)
      await navigate({ to: "/pair" })
    } else reload()
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Devices</h1>
      <Card>
        <CardHeader>
          <CardTitle>Paired with this console</CardTitle>
          <CardDescription>Unpair one you don't use anymore, or don't recognize.</CardDescription>
        </CardHeader>
        <CardContent>
          {error && <p className="text-sm text-destructive">{error}</p>}
          {!data ? (
            <Skeleton className="h-24 w-full" />
          ) : (
            <ul className="divide-y">
              {data.map((d) => (
                <li key={d.id} className="flex items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <p className="flex items-center gap-2 truncate font-medium">
                      {d.name}
                      {d.you && <Badge variant="secondary">This device</Badge>}
                    </p>
                    <p className="text-sm text-muted-foreground">Last used {ago(d.lastSeen)}</p>
                  </div>
                  <AlertDialog>
                    <AlertDialogTrigger asChild>
                      <Button variant="outline" size="sm">
                        Unpair
                      </Button>
                    </AlertDialogTrigger>
                    <AlertDialogContent>
                      <AlertDialogHeader>
                        <AlertDialogTitle>Unpair {d.name}?</AlertDialogTitle>
                        <AlertDialogDescription>
                          {d.you
                            ? "This device will need a new code from the TV to see the console again."
                            : "It stops working with this console straight away, and needs a new code from the TV to pair again."}
                        </AlertDialogDescription>
                      </AlertDialogHeader>
                      <AlertDialogFooter>
                        <AlertDialogCancel>Cancel</AlertDialogCancel>
                        <AlertDialogAction onClick={() => void unpair(d)}>Unpair</AlertDialogAction>
                      </AlertDialogFooter>
                    </AlertDialogContent>
                  </AlertDialog>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
