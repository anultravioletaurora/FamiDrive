# Glossary

The words FamiDrive's docs, options and code use, and what each one
means here. Each term links to where it's explained in full, and every
option a host sets is in [USAGE.md](USAGE.md).

## The console

### Console

A PC running FamiDrive under a TV. It boots into a menu, is played with
a controller, and never shows a desktop. The docs never call it a box.
When "console" could also mean the machine a game was made for, the
docs call that one a [system](#system).

### System

One entry in ES-DE's list of systems: an emulated console (GameCube,
PlayStation 2), a PC store (Steam, GOG), or something else with games
or apps in it (Desktop, Media, Settings). Every system is an entry in
`famidrive.systems` ([Architecture](ARCHITECTURE.md#systems-emulators-and-the-library)).

### The first console, the second console

The two real consoles FamiDrive is tested on, and the only names the
docs give them. The first is a big AMD gaming PC on a 4K120 HDR TV, with
several players and a guest. The second is a small Intel office PC at
1080p with one player, installed straight from
[INSTALLATION.md](INSTALLATION.md). Results in
[Compatibility](COMPATIBILITY.md) and [Controllers](CONTROLLERS.md) say
which one they came from.

### Lane

A kind of game a console carries, set in `famidrive.lanes`: `roms`
(emulators), `steam`, `stores` (GOG, Epic and the other PC stores,
through Heroic or Lutris) and `minecraft`. An emulation-only console is
just `[ "roms" ]` and leaves out Steam, Proton and the PC launchers.

## Players

### Player

Someone who plays on the console, listed in `famidrive.players`. Each
player is their own Linux account, with their own saves, favorites,
Steam login, RetroAchievements and RomM account. The games, the
controllers and their setup belong to the console and are shared.

### Primary player

The console's main player (`famidrive.primaryPlayer`). Their RomM token
is the one the [library pull](#library-pull) uses. On a console with one
player, that player is the primary player.

### Guest

An optional player for anyone without their own
(`famidrive.guest.enable`). The guest plays every game on the console,
but their saves stay on it: they have no RomM account.

### "Who's playing?"

The screen a console with more than one player starts on, where each
player picks themselves with the controller (famidrive-picker). The
guest counts as a player. A console with one player and no guest skips
it and goes straight into that player's [session](#session).

### Session

Everything from a player being picked until they quit: their saves and
lists brought up to date, Steam started, the menu music, then ES-DE.
Quitting ES-DE ends the session and goes back to "Who's playing?"
([Architecture](ARCHITECTURE.md#boot-to-whos-playing-to-a-game)).

## On the TV

### ES-DE

[ES-DE](https://es-de.org), the menu every game is launched from. Each
player has their own copy of its settings. FamiDrive names every game and
app the way ES-DE shows it.

### Art Book Next

The ES-DE theme FamiDrive ships. The site borrows its fonts.

### gamescope

Valve's compositor, which FamiDrive runs as the whole screen, the same
way Steam's Gaming Mode does. It gives every game the TV's resolution,
HDR and frame rate, whatever the game asks for.

### gamescope-fg

FamiDrive's tool that decides which window gamescope shows on top. ES-DE
is the base layer, and a game goes on top until it exits. Steam does this
job in Gaming Mode. FamiDrive does it itself, so Steam doesn't have to be
the shell.

### Guide menu

The menu the controller's Xbox or PlayStation button (the 8BitDo's
heart) opens over any game or ES-DE. It shows each controller with its
battery and has Resume, Quit game, and recording, and Discord Voice
Chat for a player with voice chat on.

### Select+Start

Holding Select and Start together quits the game on screen, whatever it
is (famidrive-quit). It watches the controllers without taking them from
the game.

### Toast

A small message that slides in over the menu or a game, without taking
focus: a save uploaded, a controller connected, an achievement unlocked
(famidrive-toast). Each player can move theirs or hide some kinds
(`famidrive.overlays`).

### Pad as a mouse

For the few prompts with no controller support at all, such as some of
Steam's: the stick moves a pointer and A clicks (famidrive-padmouse). An
app that can be moved through with the d-pad gets that instead.

### API and web client

famidrive-api, the console's REST API under `/api/v1/`, and the web
client it serves on the same port, for a phone or computer on the home
network (`famidrive.api`). It shows what's on the TV, the controllers,
how full the disks are and the console's updates. It only reads for
now.

### Pairing

How a phone or computer gets to use the [API](#api-and-web-client): the
console shows a six-digit code on the TV as a toast, and entering it
proves the device is in the room. The device gets a token of its own,
which can be taken back from the web client's Devices screen.

## Games

### famidrive-launch

The one command ES-DE runs for every game. It pulls the game's newest
save from RomM, runs the game under gamescope-fg, then pushes the save
back.

### Generator

A small service that watches a PC launcher's list of installed games
(Steam, Heroic, Lutris, Prism) and keeps a system in ES-DE in step with
it: one entry per installed game, with its art. A player installs and
uninstalls in the launcher itself, and ES-DE follows
([Architecture](ARCHITECTURE.md#generators-pc-lanes-without-a-scan-button)).

### Steam Input

Steam's own controller remapping. It's off by default
(`famidrive.steam.steamInput`), so a game reads the controller itself.
A game whose own controller support is missing or broken gets Steam
Input through `steamInputGames`.

### The idle Steam service

On a console with the `steam` lane, each player's Steam keeps running in
the background while no one is playing, so Remote Play and installs from
the phone app work before anyone has picked themselves on "Who's
playing?". It stops when that player's session starts its own Steam.

## RomM and saves

### RomM

[RomM](https://github.com/rommapp/romm), the server a console gets its
games, firmware and art from, and keeps every save on. It runs somewhere
other than the console, and each player has their own account on it.
It's optional: a console can play from [local ROMs](#local-roms) instead.

### RomM agent

romm-agent, the console's only link to RomM. It fills the
[shared library](#shared-library) and syncs each player's saves
([Architecture](ARCHITECTURE.md#the-romm-agent-the-consoles-only-link-to-romm)).

### Shared library

The folder every player's ES-DE reads its games, firmware and art from
(`famidrive.dataDir`, `/var/lib/famidrive` by default). Players can't
write to it. Only the library pull can.

### Library pull

The RomM agent copying RomM's games, art and firmware into the shared
library, every 30 minutes, with the primary player's token.
`famidrive.romm.collection` and `famidrive.romm.platforms` choose what
a console carries.

### Save sync

A game's save is pulled from RomM before it starts and pushed after it
exits, as the player's own RomM account. A timer every 15 minutes
catches anything a crash or a power cut missed. When two consoles saved
the same game, RomM keeps both, and a toast says so.

### RomM device

How RomM tells consoles apart. Each player's saves go up from each
console as one of that player's RomM devices, so two consoles never
overwrite each other's saves without RomM knowing.

### RomM entry added by hand

An app that isn't a ROM, such as Clone Hero or the Mii Channel, syncs its
saves under an entry someone adds to RomM once
([INSTALLATION.md](INSTALLATION.md#romm-entries-to-add-by-hand)).

### Local ROMs

ROM folders already on the console's own disks, played without RomM
(`famidrive.localRoms`).

## Building a console

### Host flake

A console's own small, private Nix flake. It holds the console's hardware
config, its `famidrive.*` settings, its server addresses and its secrets,
and imports FamiDrive. FamiDrive's repo has no hosts in it
([INSTALLATION.md](INSTALLATION.md)).

### lib.mkConsole

The function a host flake calls to build its console from FamiDrive's
own pinned nixpkgs, so every console built from the same FamiDrive
version runs the same emulator builds. That matters for netplay.
`lib.mkBox` is its old name and still works, with a warning.

### famidrive.* options

Everything a host sets, all under `famidrive.`. A host never imports
FamiDrive's modules one by one or writes into a player's home directly.
[USAGE.md](USAGE.md) lists every option.

### Endpoints

Every server address a console uses (RomM, Jellyfin, netplay servers),
in `famidrive.endpoints`. They have no defaults, so a console that needs
one and doesn't set it fails to build instead of pointing nowhere.

### playerHome

`famidrive.playerHome`: config that every player gets a copy of in their
own home (ES-DE's folder, emulator settings), written once and applied
to each player ([Architecture](ARCHITECTURE.md#famidriveplayerhome-per-player-home-manager-config)).

### seed, lockKeys, defaultKeys

The three ways FamiDrive writes a config file that the app also writes.
`seed` puts a file in only if there's none. `lockKeys` sets a few keys
back to FamiDrive's value on every rebuild and leaves the rest to the
app. `defaultKeys` sets a key only where the file has none yet, so a
player's change from the TV stays
([Architecture](ARCHITECTURE.md#config-ownership-who-writes-what)).

### Overlay

Two different things. In Nix, FamiDrive's overlay adds its own packages
and a few newer emulators to nixpkgs. On the TV, the overlays are what
draws over a game: toasts and the performance overlay (MangoHud), set in
`famidrive.overlays`.
