/// <reference types="vite/client" />
import { useEffect, useState, type ReactNode } from "react"
import { HeadContent, Link, Outlet, Scripts, createRootRoute, useRouterState } from "@tanstack/react-router"
import { Gamepad2, HardDrive, Smartphone } from "lucide-react"
import css from "@/styles.css?url"
import { cn } from "@/lib/utils"

export const Route = createRootRoute({
  head: () => ({
    meta: [
      { charSet: "utf-8" },
      { name: "viewport", content: "width=device-width, initial-scale=1, viewport-fit=cover" },
      { name: "theme-color", content: "#1b1b1d" },
      { title: "FamiDrive" },
    ],
    links: [{ rel: "stylesheet", href: css }],
  }),
  shellComponent: Document,
  component: Layout,
})

function Document({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <head>
        <HeadContent />
      </head>
      <body>
        {children}
        <Scripts />
      </body>
    </html>
  )
}

const tabs = [
  { to: "/", label: "Console", icon: Gamepad2 },
  { to: "/system", label: "System", icon: HardDrive },
  { to: "/devices", label: "Devices", icon: Smartphone },
] as const

function Layout() {
  const path = useRouterState({ select: (s) => s.location.pathname })
  // The page every route starts from (_shell.html) is drawn for "/", and
  // React keeps what it drew when it takes over: so which tab is current
  // is only shown once it has.
  const [mounted, setMounted] = useState(false)
  useEffect(() => setMounted(true), [])
  const paired = mounted && path !== "/pair"
  return (
    <div className="mx-auto flex min-h-dvh max-w-xl flex-col">
      <main className="flex-1 px-4 pt-[max(1.5rem,env(safe-area-inset-top))] pb-28">
        <Outlet />
      </main>
      {paired && (
        // A tab bar at the bottom, where a thumb reaches it on a phone.
        <nav className="ribs fixed inset-x-0 bottom-0 border-t bg-background/95 pb-[env(safe-area-inset-bottom)] shadow-[0_-8px_24px_-8px_rgb(0_0_0/0.6)] backdrop-blur">
          <ul className="mx-auto flex max-w-xl">
            {tabs.map(({ to, label, icon: Icon }) => (
              <li key={to} className="flex-1">
                <Link
                  to={to}
                  className={cn(
                    "flex flex-col items-center gap-1 border-t-2 border-transparent py-3 font-display text-xs tracking-wider text-muted-foreground uppercase italic",
                    path === to && "border-red-hot text-foreground",
                  )}
                >
                  <Icon className="size-5" />
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      )}
    </div>
  )
}
