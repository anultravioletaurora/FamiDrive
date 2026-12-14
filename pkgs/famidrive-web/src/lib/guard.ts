import { redirect } from "@tanstack/react-router"
import { token } from "@/lib/api"

/** A route's beforeLoad: pair first. */
export function needsPairing() {
  if (!token()) throw redirect({ to: "/pair" })
}
