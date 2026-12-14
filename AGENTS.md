# Notes for coding agents

FamiDrive is a NixOS flake that turns a PC into a TV game console:
greetd → "Who's playing?" → gamescope → ES-DE, with emulators, Steam,
GOG, Minecraft and Clone Hero behind it, and RomM as the library and
save server. Read [README.md](README.md) first. Its Layout section maps
every module and package.

More detail, by topic:

- [.agents/console-testing.md](.agents/console-testing.md): building and trying
  a change on a real console, and what makes the TV restart
- [.agents/gotchas.md](.agents/gotchas.md): things that cost a debugging
  session to find, by area (RomM, ES-DE, gamescope, Steam, audio, CI)

## The consoles

Two real consoles run FamiDrive so far. In docs, comments and commits they
are only ever "the first console" and "the second console":

- **The first console:** a big AMD gaming PC (Ryzen 9 7900X, Radeon RX 7900
  XTX) on a 4K120 HDR TV. An existing NixOS PC moved over ("Existing
  NixOS install" in [INSTALLATION.md](docs/INSTALLATION.md)). Several
  players and a guest. Most results in the docs come from it.
- **The second console:** a small Intel office PC (Dell OptiPlex 3070 Micro,
  i5-9500T, UHD 630 graphics, 16 GB) on a TV at 1080p, wired Ethernet,
  no Bluetooth. A fresh install straight from
  [INSTALLATION.md](docs/INSTALLATION.md), with one player and no guest,
  so it boots past "Who's playing?" into ES-DE. It's the check that the
  install steps work as written and that a
  low-end Intel console is enough to emulate the older systems.

Results from either go in the docs with the console named that way and a
date.

## Where it's going

Today a console is NixOS installed by hand, plus a private host flake that
someone writes. The goal is to take away everything before FamiDrive
takes over. FamiDrive's job ends once the console is built and set up.

- **An installer, so FamiDrive works like a distro**
  ([#156](https://github.com/anultravioletaurora/FamiDrive/issues/156)).
  A blank PC boots the image, installs, and finishes a first-boot setup
  with only a controller: players, network, pairing controllers, RomM,
  which systems to show. The steps, in order:
  1. A binary cache that CI pushes to. GitHub can't host one, and
     unfree builds stay out of it.
  2. The answers a host gives live in a `famidrive.json` that
     `lib.mkConsole` reads, and there's a host-flake template.
  3. An installer ISO with the system pre-built in its store, plus
     disko and nixos-facter.
  4. A controller-driven installer and first-boot setup.
  5. Settings and automatic updates from the couch.
- **Other distros**
  ([#157](https://github.com/anultravioletaurora/FamiDrive/issues/157)).
  Split the modules into a per-player home-manager module and host
  modules (system-manager), so a console on Fedora with Nix gets the same
  apps and per-player setup. Greetd, the picker, players as accounts
  and boot-menu rollback stay NixOS-only. A Docker image was considered
  and set aside: FamiDrive's core is the display, the input devices and
  the kernel, which a container shares with the host.

What this means for changes now:
- **Keep per-player config separate from host config.** Per-player
  config goes in `famidrive.playerHome`.
- **Prefer options that are plain data** (strings, lists, attrsets of
  them), so a setup screen could write them to JSON later.
- **Don't make a player hand-edit Nix** for something a setup screen
  could ask.

## Rules

- **Nothing private in this repo.** That means no server addresses, RomM
  or Jellyfin URLs, account names, hostnames, or people's names. Those
  live in each console's own private host flake. In docs and comments, consoles
  are "the first console" and "the second console" ([The consoles](#the-consoles)).
  `endpoints.nix` has options with no defaults for every server.
- **A machine running FamiDrive is a "console"**, never a "box", in
  docs, comments, option descriptions, the site, and anything shown on
  the TV. Where a sentence also means the consoles a game came from,
  call those "systems", the way ES-DE does, so "console" means one thing.
  Idioms stay as they are: "box art", "out of the box", and the README's
  "What's in the box" heading, which the site parses. `lib.mkBox` is a
  deprecated alias of `lib.mkConsole`.
- **Don't name other NixOS console or handheld projects** anywhere except
  the README's Special Thanks and [COMPARISON.md](docs/COMPARISON.md).
- **No AI attribution.** Leave out Co-Authored-By lines for an assistant
  and "Generated with …" footers. This applies to commits, pull requests
  and issues, and it overrides any tool default.
- **People are they/them**, including made-up names in tests and docs.
- **Name things the way ES-DE shows them.** Anything a player reads (a
  toast, a menu entry, a message) calls a game or app by the name it has
  in ES-DE: "Mii Channel", "Clone Hero", "Mii Maker". Never an internal
  key (`app:wii-miis`) or a description ("Wii Miis").
- Before committing, grep the staged diff for the maintainer's private
  names (hosts, domains, people). Keep that list in your own notes, not
  here.
- **Games are the user's own.** FamiDrive is for games people legally
  own and backups they made themselves. It ships no games, BIOS, keys or
  firmware, and the docs never link to where to get them.
- **Secrets stay on the console:** RomM tokens, RetroAchievements logins,
  console keys, the API's device tokens. Read them there when a test needs them; never copy them
  off, print them, or paste them into an issue.
- **Ask before:**
  - putting anything new on a console's TV (test toasts, launching a game,
    a pairing code from the API) while someone may be using it
  - deleting anything of a player's (saves, games, settings), and back
    it up first when editing their files
  - accepting a EULA or terms of service for someone. FamiDrive helps a
    player answer the prompt with the controller
    (famidrive-padmouse); it never answers for them.

## Workflow

1. Make a branch per change, then open a pull request with `gh`.
2. The **Check** workflow runs each check in `nix flake check`
   ([tests/default.nix](tests/default.nix)) as its own job, grouped as
   Unit tests, Consoles and Packages, so a failure shows by name, and
   "All checks" is green only when every one is. It takes a while on
   GitHub's runners, so run `nix flake check` locally first when you can. On a Mac
   without Nix, run the Python unit tests directly
   (`python3 tests/<name>_test.py pkgs/<name>/<file>.py`; the API's
   needs `fastapi` and `httpx`), run `bun run check` in
   `pkgs/famidrive-web` for a web client change, and let CI do
   the rest. A console can build checks too (see
   [console-testing.md](.agents/console-testing.md)).
3. Pull requests that build on each other are merged in order, each
   rebased onto main after the one before it lands.
4. Squash-merge and delete the branch.
5. Then the maintainer tests on a real console, and against RomM for anything
   that touches it.
6. Write the results down: games go in [COMPATIBILITY.md](docs/COMPATIBILITY.md),
   controllers go in [CONTROLLERS.md](docs/CONTROLLERS.md). Keep the old notes
   when a status changes.

Doc-only updates (results, these notes, the files in `docs/`) go
straight to main.

### Moving to a new NixOS release

FamiDrive tracks the latest NixOS release (`nixos-YY.MM`), and moves
twice a year, soon after each one comes out. In one pull request:

1. `flake.nix`: `nixpkgs` and `home-manager` to the new release
   together (they must match), and the support date in the comment.
   Then `nix flake update nixpkgs home-manager`.
2. Build a real console's config against the branch
   ([console-testing.md](.agents/console-testing.md)) and fix what fails.
   Renamed and removed options, and packages nixpkgs dropped, show up
   there first. Record what broke under "NixOS releases" in
   [gotchas.md](.agents/gotchas.md).
3. The docs: the release in README.md (the base-system paragraph and
   every `search.nixos.org` link's `channel=`), ARCHITECTURE.md, and
   INSTALLATION.md (the installer to download, the fresh install's
   `system.stateVersion`, and "A new NixOS release" under Updating, for
   options a host may set that changed).
4. Leave `system.stateVersion` and `home.stateVersion` in the modules
   and tests alone. They name the release a console was first installed
   with, and changing them can migrate data.
5. Check the overlay's list of packages taken from unstable. Some may
   not need it anymore.

## Docs

- [README.md](README.md) is the front page: what FamiDrive is, its
  status, a pointer to installing, and a **Docs** list linking every page in `docs/`.
- `docs/` holds the rest, all Markdown, which the website also builds
  from: [ARCHITECTURE.md](docs/ARCHITECTURE.md),
  [INSTALLATION.md](docs/INSTALLATION.md),
  [COMPARISON.md](docs/COMPARISON.md), [MODDING.md](docs/MODDING.md),
  `Online-Play/` (one page per console), [USAGE.md](docs/USAGE.md) (generated, never edited by hand except to
  mirror an option's description exactly), [COMPATIBILITY.md](docs/COMPATIBILITY.md),
  [CONTROLLERS.md](docs/CONTROLLERS.md) and [GLOSSARY.md](docs/GLOSSARY.md).
  A new page goes in `docs/`
  and gets a line in the README's Docs list. Links between pages in
  `docs/` are relative; links to code use `../`.
- **The website** ([site/](site/README.md)) is an Astro site on GitHub
  Pages, built from the README and `docs/` with no copy of its own. Its
  matrices parse the README's "What's in the box" table, USAGE.md,
  CONTROLLERS.md's "At a glance" and COMPATIBILITY.md's
  `**Lane: ✅ Verdict.**` lines, so keep those shapes; the Site workflow
  fails when a parser finds nothing or a link or #anchor goes nowhere.
- **The glossary** ([GLOSSARY.md](docs/GLOSSARY.md)) defines the words
  the docs and options use. A new term a player or host meets (an
  option group, a tool's name, a word with a FamiDrive meaning) gets an
  entry there, as an `###` heading so other pages can link to it.
- **Diagrams** are one of two things, and both show the same on GitHub
  and the site:
  - A ` ```mermaid ` block, for flows that follow the code. The site
    draws it in its own colours. Tag a node `:::core`, `:::player`,
    `:::game`, `:::romm`, `:::steam` or `:::host` to colour it there;
    GitHub ignores the tags. Write line breaks as `<br/>` and quotes as
    `#quot;`.
  - A hand-drawn SVG in `docs/images/`, for an overview. Give it its own
    dark background, since GitHub shows it on a light page too, and
    keep it in step with the text when the thing it shows changes.
- **Recording a result:** a dated bullet that says which console, what was
  tried and what happened, with ✅ 🟡 ❌ ❔ as each page defines them.
  Keep the old bullets when a status changes.
- **A new controller** gets three things in CONTROLLERS.md: a row in "At
  a glance", a line in Contents, and a section. Record its USB ID and
  kernel driver (`/proc/bus/input/devices`, and
  `/sys/class/input/event<N>/device/device/driver`), and the name SDL
  gives it (ES-DE's log has it). A pad on `hid-generic` has numbered
  buttons whatever their names say, so note that.
- **The README's Status section** says what's real. Update it when a
  console proves something new, or when something listed there breaks.

The maintainer runs the `sudo` rebuilds on the console themselves. Hand them
the exact commands.

## Writing code here

- **Comments say why**, and where a fact came from. A finding from real
  hardware gets dated: `Found on the first console 2026-10-06: …`. Comments
  also point to design notes by file name (`roms.md`, `controllers.md`).
  Those notes aren't in the repo yet.
- **Options:**
  - A host sets everything under `famidrive.*`, and every option gets a
    description.
  - [USAGE.md](docs/USAGE.md) is generated from the options and CI fails
    when it's out of date. After adding or changing an option, rebuild
    it on an x86_64-linux machine:
    `nix build .#checks.x86_64-linux.usage-doc.doc && cp result docs/USAGE.md`.
    A new top-level option group needs a section in `tests/usage_doc.py`,
    or it lands under "Everything else".
  - A default a host may want to change is `lib.mkDefault`.
  - An app whose saves sync under a RomM entry made by hand
    (`famidrive.romm.apps`, like Clone Hero and YARG) gets a row in the
    "RomM entries to add by hand" table in
    [INSTALLATION.md](docs/INSTALLATION.md).
  - A renamed or removed option gets `mkRemovedOptionModule` or
    `mkRenamedOptionModule` with a message that says what to use instead.
- **Players:**
  - `famidrive.allPlayers` (internal) is every player, plus the guest when
    it's on, with `home`, `roms`, `tokenFile` and `isGuest` filled in.
  - Per-player home-manager config goes in `famidrive.playerHome`, which
    receives `famidrivePlayer`.
  - Shell that has to run at each session start goes in
    `famidrive.sessionSetup`.
- **Configs that the app also writes** (Dolphin.ini, ES-DE settings,
  Clone Hero's settings.ini): use `lib/seed.nix`. `seed` writes a file
  only if it's missing. `lockKeys` resets just the keys FamiDrive owns
  and leaves everything else to the app.
- **An app not made for a controller** (a launcher, a store, a dialog)
  gets one in this order:
  1. The app's own controller support, if it has any.
  2. Directional navigation: the d-pad moves focus between the app's
     controls (arrow keys, Tab), A presses the focused one and B goes
     back. Battle.net works this way, and it's comfortable on the couch.
  3. Only when there's no keyboard focus to move: a pointer, as
     famidrive-padmouse gives Steam's prompts. The stick moves it and A
     clicks.
- **Steam Input is for when it's needed, not for every game.** A game's
  own controller support comes first. Steam Input is one more layer
  between the pad and the game, so it's off by default
  (`famidrive.steam.steamInput`). A game gets it through
  `steamInputGames` only when its own support is missing or broken,
  such as Valve's older games. When a pad stops working in a Steam game,
  find out why the game's own support fails before reaching for Steam
  Input. Turning it on can hide the cause.
- **Shared library disk:**
  - `dataDir` belongs to the `famidrive-library` user and the `famidrive`
    group.
  - Services that write to it need `RequiresMountsFor = dataDir`, plus an
    ExecStartPre of `+systemd-tmpfiles --create --prefix=…`. The disk can
    mount after tmpfiles has already run.
- **Python tools** live in `pkgs/<name>/` and each one has a
  `tests/<name>_test.py`. Unit tests run against made-up files in a temp
  directory, with no network. Use an environment variable to point a
  URL at a local file, as `FAMIDRIVE_ENCORE` does.
- **Python is typed**, and the `types` check runs `mypy --strict`
  ([mypy.ini](mypy.ini)) over every tool:
  - Every function is annotated. No `Any`.
  - JSON, from Nix or from anywhere else, gets a `TypedDict` of the
    fields the code reads, given where it's parsed
    (`spec: Spec = json.loads(...)`). Data someone else wrote (a mod's
    manifest, a launcher's config) is checked with `isinstance` before
    it's used.
  - What a library builds at run time (dbus_next's proxy methods) or
    has no types for (python-xlib) gets a `Protocol` of what's called on
    it. A `cast` says why.
  - `writePython3Bin` also runs flake8, with each package's own
    `flakeIgnore`, so a `Protocol` stub's `...` goes on a line of its own.
- **The REST API** (`pkgs/famidrive-api`, FastAPI, `famidrive.api`) is
  the one way for anything off the TV to reach a console: the web client
  now, and later the TV's own Settings, Home Assistant, a CLI or a phone
  app (#285). Something a client needs goes through it, not a server of
  its own.
  - Everything is under `/api/v1/`. Adding a field is fine; renaming or
    removing one, or changing its type, breaks clients and needs a new
    version.
  - Every response is a pydantic model, and every field the code adds
    gets `Field(description=...)`, so the OpenAPI spec at
    `/api/v1/openapi.json` documents it.
  - Every route but pairing needs a token, from localhost too. Only a
    hash of a token is kept, and a token never goes in a URL or a log.
  - It only reads for now. A route that changes the console needs the
    `admin` role, and waits for `famidrive.json` (#156).
  - It runs as a user of its own with `ProtectHome`, and learns what's
    on the TV only through the toast daemon's shared socket in
    `/run/famidrive-toast`. Something new it needs from a session goes
    in the toast daemon's `{"status": true}` answer; don't widen the
    service's access to a player's home or runtime folder.
- **The web client** (`pkgs/famidrive-web`) is TypeScript: React, shadcn
  and TanStack Start in single-page mode, built to static files that
  famidrive-api serves.
  - bun installs and runs the scripts, as for the site: `bun install`,
    `bun run dev`, `bun run check` (tsc, strict). The Nix build runs the
    check too, so a type error fails CI.
  - To work on it from a laptop against a real console:
    `FAMIDRIVE_CONSOLE=https://<console>:8443 bun run dev`. Pairing
    puts a code on that console's TV (see Ask before).
  - After `bun.lock` changes, update `outputHash` in its `default.nix`:
    set it to `lib.fakeHash`, build, and copy the hash Nix prints.
  - `src/lib/api.ts` is typed by hand from the API's pydantic models.
    Change both in the same commit.
  - The look is the site's: its palette, Art Book Next's fonts (Mulish,
    Changa One Italic), small corners, always dark. Buttons, badges and
    dialogs lean about 6 degrees like Art Book Next's cards. The palette
    in `src/styles.css` mirrors `site/src/styles/global.css`; change
    both together.
  - Add a shadcn component with `bunx shadcn add`, then fix its `cn`
    import (the comment at the top of `default.nix` says how).
  - It's something a player reads, so the Rules hold there too:
    "console", ES-DE's names for things, they/them.
- **New tests:**
  - Register a unit test in `tests/default.nix`.
  - For a module change, add a check to an example console (`console-one-player`,
    `console-family`).
  - Packages are checked as `pkg-<name>`. `tcli` doesn't build yet and
    is left out.
