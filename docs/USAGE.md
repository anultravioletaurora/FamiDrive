# Usage

Every option a console's `configuration.nix` can set, under `famidrive.`. For
setting up a console, start with [INSTALLATION.md](INSTALLATION.md).

Options without a default have to be set when the feature that uses them
is on; every other option is optional.

<!-- Generated from the option declarations by tests/usage_doc.py. CI
     fails when this file is out of date. To change it, change the
     option's description, then regenerate on an x86_64-linux machine:
     nix build .#checks.x86_64-linux.usage-doc.doc && cp result docs/USAGE.md -->

## Contents

- [The console](#the-console)
- [Players](#players)
- [Servers](#servers)
- [RomM](#romm)
- [Hardware](#hardware)
- [TV and session](#tv-and-session)
- [Menu](#menu)
- [Switch](#switch)
- [Controllers](#controllers)
- [Steam](#steam)
- [Other PC stores](#other-pc-stores)
- [Anti-cheat](#anti-cheat)
- [Media](#media)
- [Clone Hero](#clone-hero)
- [YARG](#yarg)
- [osu!](#osu)
- [Tux games](#tux-games)
- [Miis](#miis)
- [Space Cadet Pinball](#space-cadet-pinball)
- [Minecraft](#minecraft)
- [PC saves](#pc-saves)
- [Online play](#online-play)
- [File sharing](#file-sharing)
- [API and web client](#api-and-web-client)
- [Systems](#systems)
- [Everything else](#everything-else)

## The console

What the console is: on or off, which kinds of games it carries, and where its shared library lives.

### `famidrive.dataDir`

The shared library: pulled ROMs, firmware, cover art. Every player reads it; only the library pull writes it.

- **Type:** absolute path
- **Default:** `"/var/lib/famidrive"`

### `famidrive.enable`

Whether to enable FamiDrive.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.lanes`

Which launch lanes this console carries:

- `"roms"`: the consoles, through their emulators.
- `"steam"`: each player's Steam library.
- `"stores"`: each player's games from the other PC stores (GOG,
  Epic, Amazon, Battle.net, EA, Ubisoft, Humble Bundle), each
  through the launcher `stores` names for it: Lutris's in the
  Lutris system, Heroic's Epic games in the Epic system.
- `"minecraft"`: Prism Launcher's instances, in Desktop.

An emulation-only console is `[ "roms" ]` and skips Steam, Proton,
Lutris, Heroic and Prism entirely.

- **Type:** list of (one of "roms", "steam", "stores", "minecraft", "heroic", "gog")
- **Default:** 

  ```nix
  [
    "roms"
  ]
  ```

### `famidrive.localRoms`

ROM folders already on this console, by system. Every player has to be
able to read them: group `famidrive` (every player is in it) with
read access all the way down, or readable by everyone.

- **Type:** attribute set of string
- **Default:** `{ }`
- **Example:** 

  ```nix
  {
    gc = "/srv/roms/gamecube";
  }
  ```

## Players

Who plays. Each player is a Linux account and a RomM user of their own.

### `famidrive.guest.enable`

Whether to enable a Guest player on the "Who's playing?" screen, for anyone without
their own: every game on the console, their own saves kept on this console
only (no RomM), and Steam if they sign in to theirs.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.players`

Who plays on this console. Each player is their own Linux account and
their own RomM user, so each has their own Steam login, saves,
RetroAchievements and ES-DE favorites, while the ROMs, firmware and
controller setup are the console's and shared. With more than one
player (the guest counts), the console starts on a "Who's playing?"
screen, and quitting ES-DE goes back to it.

- **Type:** attribute set of (submodule)
- **Default:** `{ }`
- **Example:** 

  ```nix
  {
    alice = { };                              # Linux account and RomM user "alice"
    sam = { displayName = "Sammy"; };
  }
  ```

### `famidrive.players.<name>.avatar`

Their picture on the "Who's playing?" screen (PNG, JPEG or WebP),
drawn as a circle. Without one, a player with RomM gets the
picture from their RomM profile, fetched each time they play, and
anyone else gets their initial.

- **Type:** null or absolute path
- **Default:** `null`
- **Example:** `./avatars/alice.png`

### `famidrive.players.<name>.controllerIdleMinutes`

This player's own `famidrive.controllers.idleMinutes`: minutes a
Bluetooth controller can sit unused in their session before
FamiDrive switches it off. `null`: never.

- **Type:** null or (positive integer, meaning >0)
- **Default:** `config.famidrive.controllers.idleMinutes`
- **Example:** `30`

### `famidrive.players.<name>.displayName`

What the "Who's playing?" screen calls them.

- **Type:** string
- **Default:** the name, capitalized

### `famidrive.players.<name>.edenProfileId`

The Eden profile whose saves sync with RomM, by its save folder's
name. Usually left unset: FamiDrive uses the one Eden runs games
as. For an Eden with old saves spread over several profiles, to
say which one is real.

- **Type:** null or string
- **Default:** `null`
- **Example:** `"63CA1C4C81D775E24288780D17344942"`

### `famidrive.players.<name>.nexusmods.apiKeyFile`

Their Nexus Mods personal API key (nexusmods.com, Site
preferences, API Keys), for an account with premium.

- **Type:** null or absolute path
- **Default:** their sops secret, `<name>/nexusmods`

### `famidrive.players.<name>.nexusmods.games`

Nexus Mods collections and single mods for their games: a Steam game by its app
id, a GOG game (in Heroic or Lutris) as `gog:<GOG id>`. A
collection can be a Wabbajack list (New Vegas's NakeyJakey's,
for one), built and installed the same way.
Downloaded in the background into their cache
(~/.cache/famidrive/nexusmods), each file checked against the
collection's checksum, then installed in the game's folder,
with every file recorded and anything it replaced backed up.
A rebuild that changes this starts over: a game taken out gets
its mods removed, and one with other collections, revisions,
mods or choices gets the old install taken out and the new one put
in. See docs/MODDING.md.

- **Type:** attribute set of (submodule)
- **Default:** `{ }`
- **Example:** 

  ```nix
  {
    "1091500".collections = [ { slug = "rcuccp"; revision = 189; } ];      # Cyberpunk 2077 on Steam
    "gog:1454587428".collections = [ { slug = "ezlocx"; revision = 1; } ];  # New Vegas on GOG, a Wabbajack list
  }
  ```

### `famidrive.players.<name>.nexusmods.games.<name>.choices`

Options to pick in mods with an installer (FOMOD) that the
collection leaves to the player, by mod name: the names of the
options, as the installer shows them. Unset, each installer's
own default (its first option, when one must be picked).

- **Type:** attribute set of list of string
- **Default:** `{ }`
- **Example:** 

  ```nix
  {
    "WTNC Config" = [
      "Cyberpunk THING"
    ];
  }
  ```

### `famidrive.players.<name>.nexusmods.games.<name>.collection`

One collection for this game, put before `collections`.

- **Type:** null or (submodule)
- **Default:** `null`

### `famidrive.players.<name>.nexusmods.games.<name>.collection.revision`

Which revision of it. Pinned, like a flake input: a curator's
new revision is only used once it's set here, so a working
setup doesn't change under a player.

- **Type:** positive integer, meaning >0
- **Default:** none; required when used
- **Example:** `481`

### `famidrive.players.<name>.nexusmods.games.<name>.collection.skip`

Mods of the collection to leave out, by their Nexus Mods mod id
(the number in the mod's address, nexusmods.com/<game>/mods/<id>).
They're neither downloaded nor installed; the rest of the
collection goes in as its curator made it.

- **Type:** list of (positive integer, meaning >0)
- **Default:** `[ ]`
- **Example:** 

  ```nix
  [
    512
    711
  ]
  ```

### `famidrive.players.<name>.nexusmods.games.<name>.collection.slug`

The collection's id, the last part of its address on nexusmods.com.

- **Type:** string
- **Default:** none; required when used
- **Example:** `"iszwwe"`

### `famidrive.players.<name>.nexusmods.games.<name>.collections`

The collections (modpacks) for this game, installed in this
order: where two have the same file, the later one's wins.

- **Type:** list of (submodule)
- **Default:** `[ ]`
- **Example:** 

  ```nix
  [
    { slug = "rcuccp"; revision = 189; }   # NCR Core
    { slug = "srpv39"; revision = 129; }   # NCR - Extras
    { slug = "g0tcm4"; revision = 42; }    # High-Res Graphics Pack - MAXIMUM
  ]
  ```

### `famidrive.players.<name>.nexusmods.games.<name>.collections.*.revision`

Which revision of it. Pinned, like a flake input: a curator's
new revision is only used once it's set here, so a working
setup doesn't change under a player.

- **Type:** positive integer, meaning >0
- **Default:** none; required when used
- **Example:** `481`

### `famidrive.players.<name>.nexusmods.games.<name>.collections.*.skip`

Mods of the collection to leave out, by their Nexus Mods mod id
(the number in the mod's address, nexusmods.com/<game>/mods/<id>).
They're neither downloaded nor installed; the rest of the
collection goes in as its curator made it.

- **Type:** list of (positive integer, meaning >0)
- **Default:** `[ ]`
- **Example:** 

  ```nix
  [
    512
    711
  ]
  ```

### `famidrive.players.<name>.nexusmods.games.<name>.collections.*.slug`

The collection's id, the last part of its address on nexusmods.com.

- **Type:** string
- **Default:** none; required when used
- **Example:** `"iszwwe"`

### `famidrive.players.<name>.nexusmods.games.<name>.domain`

The game's name on Nexus Mods (nexusmods.com/<domain>/mods), for
its `mods`. null: FamiDrive's own for the games it knows
(Cyberpunk 2077, Star Wars Jedi: Fallen Order, Fallout: New Vegas).

- **Type:** null or string
- **Default:** `null`
- **Example:** `"stardewvalley"`

### `famidrive.players.<name>.nexusmods.games.<name>.launchOptions`

The game's launch options in Steam while it's modded, for this
player only, over the console's. null: the console's (`steam.launchOptions`,
or FamiDrive's own for the game). A Steam game only; set back
when the game is taken out.

- **Type:** null or string
- **Default:** what loads the mods, for a game FamiDrive knows (lib/steam-games.nix), unless `steam.launchOptions` has the game
- **Example:** `"WINEDLLOVERRIDES=\"winmm,version=n,b\" %command% --launcher-skip"`

### `famidrive.players.<name>.nexusmods.games.<name>.mods`

Single mods for this game, outside any collection, installed
after its collections in this order: where one has the same file
as a collection, the mod's wins. Placed by the game's own rules,
as Vortex's extension for it would (only Cyberpunk 2077's and
Star Wars Jedi: Fallen Order's so far), or by its installer
(FOMOD), with `choices` by the mod's name.

- **Type:** list of (submodule)
- **Default:** `[ ]`
- **Example:** `[ { id = 40335; file = 123456; } ]`

### `famidrive.players.<name>.nexusmods.games.<name>.mods.*.file`

Which of the mod's files, by its file id: the `file_id` in the
address of its Manual download button on the Files tab. Pinned
like a collection's revision: a mod's update is a new file, and
FamiDrive uses one only once it's set here.

- **Type:** positive integer, meaning >0
- **Default:** none; required when used
- **Example:** `123456`

### `famidrive.players.<name>.nexusmods.games.<name>.mods.*.id`

The mod's id, the number in its address (nexusmods.com/<game>/mods/<id>).

- **Type:** positive integer, meaning >0
- **Default:** none; required when used
- **Example:** `40335`

### `famidrive.players.<name>.overlays.performance.enable`

MangoHud's performance overlay (frame rate, frame times, CPU and
GPU load and temperatures) over every game and the menu, through
gamescope's `--mangoapp`. Takes effect at the player's next
session.

- **Type:** null or boolean
- **Default:** the console's (`famidrive.overlays`)

### `famidrive.players.<name>.overlays.performance.layout`

`"column"`: one stat under another. `"row"`: all of them on one
line, a bar along the edge it's placed at.

- **Type:** null or one of "column", "row"
- **Default:** the console's (`famidrive.overlays`)

### `famidrive.players.<name>.overlays.performance.position`

Where the performance overlay shows up.

- **Type:** null or one of "top-left", "top-center", "top-right", "middle-left", "middle-right", "bottom-left", "bottom-center", "bottom-right"
- **Default:** the console's (`famidrive.overlays`)

### `famidrive.players.<name>.overlays.performance.settings`

Any other MangoHud setting, by its name in MangoHud.conf, over
FamiDrive's: `true` turns one on, `false` off, anything else is
its value. For example `{ font_size = 20; background_alpha = 0.2; }`.

- **Type:** null or (attribute set of (boolean or signed integer or floating point number or string))
- **Default:** the console's (`famidrive.overlays`)

### `famidrive.players.<name>.overlays.performance.show`

What it shows, in this order: `"fps"` (frame rate), `"frametime"`
(frame time, and its graph), `"cpu"` and `"gpu"` (load, in
percent), `"cpu_temp"` and `"gpu_temp"`, `"ram"` and `"vram"`
(memory and graphics memory in use).

- **Type:** null or (list of (one of "cpu", "cpu_temp", "fps", "frametime", "gpu", "gpu_temp", "ram", "vram"))
- **Default:** the console's (`famidrive.overlays`)

### `famidrive.players.<name>.overlays.toasts.hide`

Kinds of toast not to show: `"notice"` (a save uploaded and the
like), `"alert"` (something went wrong), `"progress"` (downloads
and other background work), `"achievement"` (RetroAchievements
unlocks). Toasts are always on; this is how to quiet some.

- **Type:** null or (list of (one of "notice", "alert", "progress", "achievement"))
- **Default:** the console's (`famidrive.overlays`)

### `famidrive.players.<name>.overlays.toasts.position`

Where toasts show up.

- **Type:** null or one of "top-left", "top-center", "top-right", "middle-left", "middle-right", "bottom-left", "bottom-center", "bottom-right"
- **Default:** the console's (`famidrive.overlays`)

### `famidrive.players.<name>.overlays.voice.enable`

A panel over the game or menu with who's in the player's voice
channel and who's talking. Not drawn yet: turning this on saves
the setting, nothing more, until #168's overlay daemon exists.

- **Type:** null or boolean
- **Default:** the console's (`famidrive.overlays`)

### `famidrive.players.<name>.overlays.voice.hideWhenIdle`

Hidden entirely when nobody's talking.

- **Type:** null or boolean
- **Default:** the console's (`famidrive.overlays`)

### `famidrive.players.<name>.overlays.voice.position`

Where it shows up.

- **Type:** null or one of "top-left", "top-center", "top-right", "middle-left", "middle-right", "bottom-left", "bottom-center", "bottom-right"
- **Default:** the console's (`famidrive.overlays`)

### `famidrive.players.<name>.overlays.voice.show`

What it shows: `"members"` (everyone in the channel),
`"speaking"` (whoever's talking right now), `"self"` (the
player's own mute and deafen state).

- **Type:** null or (list of (one of "members", "speaking", "self"))
- **Default:** the console's (`famidrive.overlays`)

### `famidrive.players.<name>.owner`

Their RomM username. Their token is issued by this user, the console
registers as one of this user's RomM devices, and their saves go
up under it. One owner across several consoles shares saves;
different owners never do (multi-box.md "Per-user saves").

- **Type:** string
- **Default:** `"‹name›"`

### `famidrive.players.<name>.retroAchievements.hardcore`

Hardcore mode: unlocks count for more on RetroAchievements, and
save states, rewind, slow motion and cheats are off.

- **Type:** boolean
- **Default:** `false`

### `famidrive.players.<name>.retroAchievements.passwordFile`

A file with their RetroAchievements password, readable by their account.

- **Type:** null or absolute path
- **Default:** their sops secret, `<name>/retroachievements`

### `famidrive.players.<name>.retroAchievements.username`

Their RetroAchievements username. Set, their RetroArch, Dolphin
and PCSX2 are signed in at the start of each of their sessions,
and unlocks show as toasts. Their password is a sops secret,
`<name>/retroachievements`, unless `passwordFile` says otherwise.

- **Type:** null or string
- **Default:** `null`

### `famidrive.players.<name>.romm.tokenFile`

Their RomM Client API Token (rmm_...), decrypted by sops-nix.

- **Type:** null or absolute path
- **Default:** their sops secret, `<name>/romm`

### `famidrive.players.<name>.rpcn.username`

Their RPCN username: what other players see in lobbies, 3 to 16
letters, digits, - or _. Their RomM username unless it's set;
an account made in RPCS3 under another name goes here.

- **Type:** string
- **Default:** `owner`
- **Example:** `"alice-ps3"`

### `famidrive.players.<name>.smb.passwordFile`

A file with their SMB password, readable by root, set as
their password at each boot. Unset, they set one once on the
console with `sudo smbpasswd -a <user>`. Samba keeps its own
passwords: it can't check their Linux one.

- **Type:** null or absolute path
- **Default:** `null`
- **Example:** `"/run/secrets/alice/smb"`

### `famidrive.players.<name>.thunderstore.games`

Thunderstore (BepInEx) mods for their Steam games, by app id.
Valheim (892970) and Risk of Rain 2 (632360) need only `mods`;
another game also needs its `bepinex` pack and `launchOptions`.
Put in their own Steam library's copy of the game at each
rebuild, with BepInEx turned on for them only. A game taken out
keeps its files but starts unmodded (its launch options are
cleared). See docs/MODDING.md.

- **Type:** attribute set of (submodule)
- **Default:** `{ }`
- **Example:** 

  ```nix
  {
    "892970".mods = {   # Valheim
      "ValheimModding-Jotunn-2.30.2" = "sha256-…";
    };
    "632360".mods = {   # Risk of Rain 2
      "tristanmcpherson-R2API-5.0.5" = "sha256-…";
    };
  }
  ```

### `famidrive.players.<name>.thunderstore.games.<name>.bepinex.hash`

Hash of that package's download.

- **Type:** string
- **Default:** the game's, for Valheim and Risk of Rain 2

### `famidrive.players.<name>.thunderstore.games.<name>.bepinex.package`

The game's BepInExPack on Thunderstore, by Author-Name-Version.

- **Type:** null or string
- **Default:** the game's, for Valheim and Risk of Rain 2
- **Example:** `"bbepis-BepInExPack-5.4.2122"`

### `famidrive.players.<name>.thunderstore.games.<name>.launchOptions`

The game's launch options in Steam that load BepInEx, for this
player only: a Windows game under Proton needs the winhttp
override above. null: the console's (`steam.launchOptions`). Set
back when the game is taken out.

- **Type:** null or string
- **Default:** the game's, for Valheim and Risk of Rain 2 (lib/steam-games.nix), unless `steam.launchOptions` has the game
- **Example:** `"WINEDLLOVERRIDES=\"winhttp=n,b\" %command%"`

### `famidrive.players.<name>.thunderstore.games.<name>.mods`

Thunderstore packages, by Author-Name-Version, each with the hash
of its download (leave it "" and the build error gives the right
one). Dependencies aren't added for you: list them too, as a
server's list does (a missing one is logged).

- **Type:** attribute set of string
- **Default:** `{ }`
- **Example:** 

  ```nix
  {
    "RandyKnapp-EquipmentAndQuickSlots-3.1.3" = "sha256-…";
    "ValheimModding-Jotunn-2.30.2" = "sha256-…";
  }
  ```

### `famidrive.players.<name>.thunderstore.games.<name>.onlyListed`

Turn off plugins that aren't listed (they're moved to
BepInEx/plugins-off, not deleted), so the game matches a
server's pack exactly. Off: plugins added by hand stay on.

- **Type:** boolean
- **Default:** `true`

### `famidrive.players.<name>.user`

Their Linux account. Made if it doesn't exist yet.

- **Type:** string
- **Default:** `"‹name›"`

### `famidrive.players.<name>.voice.discord.client`

`"discord"`, the official app, or a client mod's desktop
app: `"vesktop"` (Vencord) or `"equibop"` (Equicord). The
official app is the default so this keeps working on
Discord's own terms; Vesktop and Equibop are there for a
player who wants one, and are what the overlay this issue
describes will need a plugin for once it's built.

- **Type:** one of "discord", "vesktop", "equibop"
- **Default:** `"discord"`

### `famidrive.players.<name>.voice.discord.enable`

Whether to enable Discord voice chat alongside a game, running the whole
session, hidden until "Discord Voice Chat" in the Guide menu
or in Settings brings it up over whatever is on screen.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.players.<name>.voice.discord.mic`

PipeWire source to use as their microphone in voice chat (its
name, as `pactl list sources short` shows it), set as the
default input for their session. Null leaves whatever
PipeWire already picked.

- **Type:** null or string
- **Default:** `null`
- **Example:** `"alsa_input.usb-Logitech_HD_Webcam_C920-02.analog-stereo"`

### `famidrive.primaryPlayer`

The console's main player. Their RomM token is the one the shared
library and firmware are pulled with, and it's whose PC saves sync
(`pcSaves`). Needed once there's more than one player.

- **Type:** null or string
- **Default:** the only player, when there's one
- **Example:** `"alice"`

## Servers

Your servers' addresses. None has a default: they're yours, not FamiDrive's. Each is only read when the feature that uses it is on, so a console that doesn't use one doesn't set it.

### `famidrive.endpoints.dolphinTraversal`

Dolphin's traversal server (GameCube and Wii netplay). Needs a port forward: it sees players' real addresses.

- **Type:** string
- **Default:** none; required when used
- **Example:** `"traversal.example.com"`

### `famidrive.endpoints.dolphinTraversalPort`

The Dolphin traversal server's port.

- **Type:** 16 bit unsigned integer; between 0 and 65535 (both inclusive)
- **Default:** `6262`

### `famidrive.endpoints.edenRoomHost`

Eden room server (Switch online), `eden-room`, which ships with nixpkgs' eden.

- **Type:** string
- **Default:** none; required when used
- **Example:** `"eden.example.com"`

### `famidrive.endpoints.edenRoomPort`

The Eden room server's port.

- **Type:** 16 bit unsigned integer; between 0 and 65535 (both inclusive)
- **Default:** `24872`

### `famidrive.endpoints.jellyfin`

Jellyfin's public URL, the same from every console on or off the LAN.

- **Type:** string
- **Default:** none; required when used
- **Example:** `"https://jellyfin.example.com"`

### `famidrive.endpoints.retroarchTunnel`

RetroArch netplay relay (its MITM tunnel server), host and port.

- **Type:** string
- **Default:** none; required when used
- **Example:** `"netplay.example.com:55435"`

### `famidrive.endpoints.romm`

RomM base URL, over HTTPS (behind a reverse proxy) so consoles off the LAN can reach it.

- **Type:** string
- **Default:** none; required when used
- **Example:** `"https://romm.example.com"`

### `famidrive.endpoints.rpcn`

RPCN server (PS3 online, RPCS3), host and optional port: RPCS3's public one unless set. A self-hosted one needs a port forward, since it signals peer-to-peer connections.

- **Type:** string
- **Default:** `"np.rpcs3.net"`
- **Example:** `"rpcn.example.com:31313"`

### `famidrive.endpoints.xeniaWebServices`

Xenia web services (Xbox 360 online), a plain REST API behind the reverse proxy.

- **Type:** string
- **Default:** none; required when used
- **Example:** `"https://xenia.example.com"`

## RomM

The game library, firmware and console saves, from your own [RomM](https://github.com/rommapp/romm). Optional: a console can also run from ROM folders already on it (`localRoms`).

### `famidrive.romm.collection`

RomM collection this console mirrors locally, or null for everything.
What a console carries is managed in RomM's web UI, not here.

- **Type:** null or string
- **Default:** `null`
- **Example:** `"Living Room"`

### `famidrive.romm.enable`

Pull the library, firmware and console saves from RomM. Off for a
console whose ROMs are already on local disk (`localRoms`) while the
RomM agent is unproven: saves then stay local, exactly like before
FamiDrive. Also gates the per-console sops secret, so a console with this
off needs no sops setup at all.

- **Type:** boolean
- **Default:** `true`

### `famidrive.romm.firmwarePlatforms`

RomM platform slugs whose firmware gets pulled. A platform with none in RomM costs one empty request.

- **Type:** list of string
- **Default:** every RomM platform this console has a system for

### `famidrive.romm.platforms`

RomM platforms (their slugs, as in RomM's URLs) this console mirrors,
or null for every platform it has a system for. Works with
`collection`: both set, a console gets that collection's games on
these platforms.

- **Type:** null or (list of string)
- **Default:** `null`
- **Example:** 

  ```nix
  [
    "ngc"
    "wii"
  ]
  ```

### `famidrive.romm.saveHistory`

Versions of each game's save RomM keeps for a player: every push
adds one, and RomM deletes the oldest beyond this. Only FamiDrive's
own save slots; saves uploaded to RomM by hand are left alone.

- **Type:** integer between 1 and 100 (both inclusive)
- **Default:** `3`

### `famidrive.romm.url`

The RomM server this console uses. Set `endpoints.romm` instead; this is for a console that uses a different RomM than the rest.

- **Type:** string
- **Default:** `config.famidrive.endpoints.romm`

## Hardware

The console's graphics card. AMD is tested, Intel should just work, Nvidia is untested.

### `famidrive.gpu`

The console's graphics card, for its drivers. `famidrive-hardware` on
the console lists its cards and the setting to use.

- `"auto"` (the default): AMD and Intel cards, both through Mesa,
  plus Intel's video decoder for Kodi. Nothing to choose for either.
- `"amd"`, `"intel"`: the same as `"auto"`, said outright.
  AMD is what FamiDrive is tested on; Intel should just work.
- `"nvidia"`: Nvidia's own driver (its open kernel module, for RTX
  20-series cards and newer), with kernel modesetting, which
  gamescope needs, its video decoder, and the long-term kernel,
  which Nvidia's driver keeps up with. Untested: results welcome
  in docs/COMPATIBILITY.md.

- **Type:** one of "auto", "amd", "intel", "nvidia"
- **Default:** `"auto"`

## TV and session

The picture, and what happens to the TV on a rebuild.

### `famidrive.boot.secureBoot.enable`

Boot with Secure Boot on, through Limine. Fortnite's anti-cheat
needs Secure Boot. Limine takes the place of systemd-boot or GRUB
as the boot menu, and still lists generations to roll back to. It
is signed with keys sbctl makes on the console (in `/var/lib/sbctl`),
and it checks each generation's kernel and initrd against hashes
in its signed config. Needs a UEFI PC.

The first rebuild with this on makes the keys. If the PC's
firmware is in Setup Mode at that point, the rebuild also enrolls
them, alongside Microsoft's and the firmware's own keys
(`sbctl enroll-keys -m -f`), so graphics cards and other operating
systems still boot. Then turn Secure Boot on in the firmware. The
steps are in INSTALLATION.md, under "Secure Boot".

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.boot.splash.earlyGraphics`

Load the graphics driver in the initrd (by `famidrive.gpu`: AMD,
Intel, or both for `"auto"`), so the boot screen is drawn at the
TV's own resolution from the start. Without it, the boot screen
starts on the firmware's low-resolution framebuffer, scaled up
by `famidrive.display.scale`, until the driver loads from the
system disk. Found on both test consoles 2026-10-10: a blocky
spinner for the first 13 seconds. Costs a larger initrd (the
driver and its firmware).

- **Type:** boolean
- **Default:** `true`

### `famidrive.boot.splash.enable`

Whether to enable a boot screen (Plymouth) in place of the kernel's text while the console starts.

- **Type:** boolean
- **Default:** `true`
- **Example:** `true`

### `famidrive.boot.splash.theme`

The Plymouth theme. `"bgrt"` (the default) shows the computer's
own logo with a spinner, when its firmware provides a logo (not
every PC's does; the spinner alone shows otherwise). `"spinner"`
is the same without the logo. A theme from another package needs it in
`themePackages` too.

- **Type:** string
- **Default:** `"bgrt"`
- **Example:** `"spinner"`

### `famidrive.boot.splash.themePackages`

Packages with more Plymouth themes, for `theme`.

- **Type:** list of package
- **Default:** `[ ]`
- **Example:** `[ (pkgs.adi1090x-plymouth-themes.override { selected_themes = [ "rings" ]; }) ]`

### `famidrive.cec.enable`

Whether to enable HDMI-CEC TV power-on. Deferred to project phase 2 (spec.md); off by
default and untested. AMD discrete GPUs don't expose CEC on Linux, so
on those it also needs a USB-CEC adapter (tv-interface.md).

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.display.cursorScale`

The mouse pointer's size, as the screen height it's drawn for
(gamescope's `--cursor-scale-height`): at 720 it's three times as
large on a 4K TV and one and a half times on a 1080p one. The
pointer only shows when something needs it, such as the controller
as a mouse over a game's setup window. A TV across the room needs
it larger than a desktop monitor does. Found on the first console
2026-10-10: at its own size, the pointer was tiny on a 4K TV.
`null` leaves it at the size programs ask for.

- **Type:** null or (positive integer, meaning >0)
- **Default:** `720`
- **Example:** `1080`

### `famidrive.display.hdr`

Whether this console's TV does HDR. On: gamescope outputs HDR and Proton
games are told they may use it. Off (the default): plain SDR, nothing
to go wrong on a TV that doesn't support it.

- **Type:** boolean
- **Default:** `false`

### `famidrive.display.refresh`

Refresh rate gamescope asks the TV for. null = the TV's preferred mode.

- **Type:** null or (positive integer, meaning >0)
- **Default:** `null`
- **Example:** `120`

### `famidrive.display.scale`

How much to enlarge things for this TV. Several couch problems, one
number:
  - Chromium's own UI scale (`--force-device-scale-factor`),
    passed to Discord, Vesktop and Equibop (`voice.nix`) and to
    Heroic (`stores.nix`): their fonts and icons are a desktop
    app's, tiny from a couch.
  - Lutris's window (`stores.nix`): GTK's scale, rounded to the
    nearest whole number, with its text at this scale exactly.
  - Plymouth's boot screen (`boot.nix`), rounded to the
    nearest whole number and clamped to 1-4, the only sizes it has
    pre-rendered images for.
It can't tell how far away a TV is: the default, 1.5, is sized for
a 4K TV (rounding to 2 for Plymouth); use 1 on a 1080p one.

- **Type:** signed integer or floating point number
- **Default:** `1.5`
- **Example:** `2`

### `famidrive.display.vrr`

Variable refresh rate (FreeSync / HDMI VRR): the TV follows the
game's frame rate. Smoother when a game dips below the refresh rate,
but many TVs pulse in brightness when the frame rate is low or
uneven. Found on the first console 2026-10-05: Jackbox Party Pack 6
pulsed on the TV with it on. Off by default, like `hdr`: turn it on
for a TV that handles it well.

- **Type:** boolean
- **Default:** `false`

### `famidrive.session.restartOnSwitch`

Restart the TV's session on `nixos-rebuild switch` when the switch
changed it, so the new one is what's on screen. Whatever is running
on the TV closes (back to "Who's playing?" or the menu). Off: the
new session starts at the next reboot or
`systemctl restart display-manager`, as on plain NixOS.

- **Type:** boolean
- **Default:** `true`

## Menu

ES-DE, the menu everything launches from.

### `famidrive.esde.musicVolume`

Volume of the menu's music, 0 to 100. ES-DE has no music of its own:
FamiDrive plays each player's `~/ES-DE/music` (MP3, OGG, FLAC, ...)
shuffled behind the menu, paused while a game or app is open.
Players without music files get none.

- **Type:** integer between 0 and 100 (both inclusive)
- **Default:** `50`

### `famidrive.esde.nowPlaying`

Whether the menu's music shows a toast as each song starts: its
title and artist (from the file's tags; the file name when it has
none).

- **Type:** boolean
- **Default:** `true`

### `famidrive.esde.skipFolders`

Folders, at any depth under a system's ROMs, that ES-DE shouldn't
list: a game's DLC, updates and the like, which the emulator installs
or applies, not something to launch. Matched by name, ignoring case.
Each one gets an empty `noload.txt`, ES-DE's own "skip this folder"
marker, at boot and on every switch.

- **Type:** list of string
- **Default:** 

  ```nix
  [
    "dlc"
    "update"
    "updates"
    "patch"
    "patches"
    "mod"
    "mods"
    "manual"
    "manuals"
  ]
  ```

### `famidrive.esde.theme`

ES-DE theme, symlinked in and selected. null = ES-DE's bundled default.

- **Type:** null or (submodule)
- **Default:** [Art Book Next](https://github.com/anthonycaccese/art-book-next-es-de), pinned
- **Example:** `{ name = "my-theme"; src = ./themes/my-theme; }`

### `famidrive.esde.theme.defaults`

The theme's options a new player starts with, as ES-DE's
settings (`ThemeVariant`, `ThemeColorScheme`, `ThemeTransitions`,
`ThemeAspectRatio`, `ThemeFontSize`), by the theme's own IDs (from
its capabilities.xml), not the names its menu shows. Set only when
the player has none yet, so what they choose on the TV stays.

- **Type:** attribute set of string
- **Default:** `{ }`
- **Example:** 

  ```nix
  {
    ThemeColorScheme = "dark-outline";
  }
  ```

### `famidrive.esde.theme.name`

Folder name under ES-DE/themes/, which is also ES-DE's Theme setting.

- **Type:** string
- **Default:** none; required when used

### `famidrive.esde.theme.src`

The theme's files.

- **Type:** absolute path
- **Default:** none; required when used

## Switch

Switch games that run in Ryujinx instead of Eden.

### `famidrive.switch.ryujinx.games`

Switch games to run in Ryujinx instead of Eden, by title ID. For
games, or mods, that only work there: HewDraw Remix for Smash
Ultimate (`01006A800016E000`) needs Skyline plugins, which Eden
can't run. Each player's save for the game is the same one Eden
would use, so switching a game between the two keeps it.

- **Type:** list of string matching the pattern 0100[0-9A-Fa-f]{12}
- **Default:** `[ ]`
- **Example:** 

  ```nix
  [
    "01006A800016E000"
  ]
  ```

### `famidrive.switch.ryujinx.memory`

The memory Ryujinx gives the Switch it emulates. A real Switch has
4 GiB; modded games need more. Found on the first console 2026-10-07:
Smash Ultimate with HewDraw Remix and all its DLC ran out at 4 GiB
(`MapPhysicalMemory() = LimitReached` in Ryujinx's log) and crashed
on the character select screen. HDR's own guides ask for 8 GiB.

Passed as `--dram-size`: started with `--no-gui`, Ryujinx takes
its settings from the command line, not from Config.json.

- **Type:** one of "4GiB", "6GiB", "8GiB", "12GiB"
- **Default:** `"8GiB"`

### `famidrive.switch.ryujinx.package`

The Ryujinx to run them with: nixpkgs' Ryubing, or a canary build.

- **Type:** package
- **Default:** `pkgs.ryubing`

## Controllers

How controllers reach the emulators. Per-controller results are in [CONTROLLERS.md](CONTROLLERS.md).

### `famidrive.controllers.bluetoothPairing`

A Controllers system with "Pair a Controller" (always first), and a
"Forget" entry for each paired controller: Bluetooth pairing from
the couch, with no SSH. The entries appear only on a console with a
Bluetooth adapter (ES-DE hides a system with nothing in it).

- **Type:** boolean
- **Default:** `true`

### `famidrive.controllers.faceButtons`

How a modern pad's A/B/X/Y reach the GameCube and the Switch, whose
layouts differ from an Xbox-style pad's.

- `"labels"`: pressing the button printed A is A in the game, and so
  on. What you see is what you get, but B and X sit somewhere else
  than on the original console.
- `"positions"`: buttons keep the original console's places. On the
  Switch, the bottom button is B and the right one A; on the
  GameCube and the N64, B is left (and the GameCube's X right),
  whatever the pad says.

On the N64 (RetroArch's Mupen64Plus-Next), "labels" puts the N64's
B on the pad's B and the C button that was there on X. Found on the
first console 2026-10-06: Mario Party 3's dialog skipped ahead on X.

In Eden this applies to the pads FamiDrive knows (see
`gamecube.ports`) once Eden has set one up; other pads keep Eden's
own mapping.

- **Type:** one of "labels", "positions"
- **Default:** `"labels"`

### `famidrive.controllers.gamecube.ports`

What's in each GameCube port in Dolphin, port 1 first. Ports left off
the end are empty. Each entry is one of:

- `"gamepad"`: whichever controller is connected when the game
  starts: the first `"gamepad"` port gets the first pad, and so on,
  modern pads before GameCube controllers on the official adapter.
  Any model works; nothing is tied to one pad.
- a known controller's short name, such as `"8bitdo-ultimate-2"`. Name
  the same model twice for two of them; the first one connected is
  the lower port.
- any other controller's SDL name, as Dolphin shows it.
- `"adapter"`: a real GameCube controller on the official adapter
  (Wii U / Switch GameCube adapter).
- `"none"`: nothing in this port.

These ports are rebuilt on every switch. Changes made in Dolphin's own
controller screens don't last, on purpose.

- **Type:** list of string
- **Default:** 

  ```nix
  [
    "gamepad"
  ]
  ```
- **Example:** 

  ```nix
  [
    "8bitdo-ultimate-2"
    "8bitdo-ultimate-2"
    "adapter"
  ]
  ```

### `famidrive.controllers.idleMinutes`

Minutes a Bluetooth controller can sit unused before FamiDrive
switches it off, to save its battery. A toast says so a minute
before; pressing anything keeps it on. `null`: never. A player can
set their own with `players.<name>.controllerIdleMinutes`; the guest
gets this one. Controllers on a 2.4 GHz dongle or USB can't be
switched off by the console, and keep their own sleep timer.

- **Type:** null or (positive integer, meaning >0)
- **Default:** `10`
- **Example:** `30`

### `famidrive.controllers.instruments`

USB ids (vendor:product) of instrument adapters: guitars and drums
for rhythm games. Clone Hero and YARG see them; Steam games and
SuperTux don't, since SDL takes any of them for a game controller,
and one plugged in first became player 1. Found on the first console
2026-10-09: Call of Duty: WWII read the guitar adapter instead of
the 8BitDo. The default is raphnet's WUSBMote (Wii guitars and
drums).

- **Type:** list of string matching the pattern [0-9a-fA-F]{4}:[0-9a-fA-F]{4}
- **Default:** 

  ```nix
  [
    "289b:0080"
  ]
  ```
- **Example:** 

  ```nix
  [
    "289b:0080"
    "12ba:0100"
  ]
  ```

### `famidrive.controllers.wii.balanceBoard`

A real Wii Balance Board, connected like a real Wii Remote (the
sync button under its battery cover).

- **Type:** boolean
- **Default:** `false`

### `famidrive.controllers.wii.bluetoothPassthrough`

Hand a Bluetooth adapter to the emulated Wii entirely, as a real
Wii's Bluetooth chip. The most faithful way to use real remotes
(pairing is remembered, as on a Wii), but it needs an adapter
Dolphin supports, and that adapter is then of no use to anything
else on the console, so it should be a second one. Untested.

- **Type:** boolean
- **Default:** `false`

### `famidrive.controllers.wii.remotes`

What's in each Wii Remote slot in Dolphin, player 1 first. Slots
left off the end are empty. Each entry is one of:

- `"real"`: a first-party Wii Remote over Bluetooth. Dolphin keeps
  looking for remotes, so pressing 1 + 2 (or the red sync button)
  connects one at any time, also mid-game. Everything a remote
  has works, including its speaker, Nunchuk and Classic
  Controller.
- `"emulated"`: Dolphin's emulated Wii Remote, played with a modern
  pad. Its bindings are still Dolphin's own, made in its controller
  screens; FamiDrive doesn't set them yet.
- `"none"`: nothing in this slot.

Rebuilt on every switch, like the GameCube ports.

- **Type:** list of (one of "real", "emulated", "none")
- **Default:** 

  ```nix
  [
    "emulated"
  ]
  ```
- **Example:** 

  ```nix
  [
    "real"
    "real"
    "real"
    "real"
  ]
  ```

### `famidrive.controllers.wii.speaker`

Play game sounds through real Wii Remotes' speakers.

- **Type:** boolean
- **Default:** `true`

### `famidrive.controllers.xboxWirelessAdapter`

Turn on xone, the driver for Microsoft's Xbox Wireless Adapter (the
USB dongle that connects Xbox One and Series controllers without
Bluetooth). Only the dongle needs it: those controllers already work
over Bluetooth (xpadneo) and over a USB cable (`xpad`).

Off by default, because xone replaces the kernel's `xpad` driver
with xpad-noone, a copy without Xbox One support, so that the two
don't fight over wired Xbox One pads. xpad-noone still drives Xbox
360 pads, and 8BitDo pads in XInput mode. xone also blocks
`mt76x2u`, the driver for some MediaTek USB Wi-Fi adapters, since
the dongle uses the same chip.

- **Type:** boolean
- **Default:** `false`

### `famidrive.controllers.xpadneo`

Turn on xpadneo, the driver for Xbox One and Series controllers over
Bluetooth, the Elite Series 2 included. It gives them the standard
Xbox layout, rumble (the triggers' motors too) and the Elite's
paddle profiles. Without it the kernel's generic HID driver takes
them, with buttons in another order and often no rumble.

Harmless on a console without Bluetooth, and with the Xbox Wireless
Adapter (`xboxWirelessAdapter`): that's a different driver for a
different connection.

Off with `famidrive.antiCheat` on, and it can't be turned back on
there: that kernel only loads drivers CachyOS signed.

- **Type:** boolean
- **Default:** `true`, or `false` with `famidrive.antiCheat` on

## Steam

The Steam lane (`lanes` has `"steam"`).

### `famidrive.steam.compatTools`

Per-game Proton pins, by game name (as Steam and ES-DE show it) or
Steam app id: what Steam's "Force the use of a specific Steam Play
compatibility tool" sets. Tool names are Steam's internal ones
(`proton_experimental`, `proton_10`, `proton_hotfix`, or a custom
tool's folder name such as `GE-Proton`). Mostly for games whose
native Linux build Steam still prefers but which no longer works,
like Rocket League.

This is for settling on a choice. To try versions out without a
rebuild, use Steam Settings in ES-DE's Steam system (Big Picture →
the game → Properties → Compatibility). Pinned games are set back to
their pin at the start of each session, before Steam starts; other
games keep whatever Steam was told. Names of games that aren't
installed yet are skipped until they are.

- **Type:** attribute set of string
- **Default:** `{ }`
- **Example:** 

  ```nix
  {
    "1091500" = "GE-Proton";
    "Rocket League" = "proton_experimental";
  }
  ```

### `famidrive.steam.defaultLaunchOptions`

Give games FamiDrive knows about the launch options they need
(lib/steam-games.nix), so nobody has to find them out again:
Cyberpunk 2077 skips its launcher (`--launcher-skip`), whose window
stays black on the TV, and a player's modded games load their mods
(Cyberpunk 2077 through Nexus Mods; Valheim and Risk of Rain 2
through Thunderstore). A game in `launchOptions` gets that instead.
Off: only what `launchOptions` and players' own set.

- **Type:** boolean
- **Default:** `true`

### `famidrive.steam.launchOptions`

Games' launch options, by name (as Steam and ES-DE show it) or app
id. Set at the start of each session; a game not listed keeps what
was set in Steam, or gets FamiDrive's own (`defaultLaunchOptions`).
A game set here gets exactly this, in place of FamiDrive's, for
every player, mods or not.

- **Type:** attribute set of string
- **Default:** `{ }`
- **Example:** 

  ```nix
  {
    "Cyberpunk 2077" = "WINEDLLOVERRIDES=\"winmm,version=n,b\" %command% --launcher-skip";
  }
  ```

### `famidrive.steam.offlineGames`

Steam games, by app id, that the Guide menu freezes while it's open,
so they're paused, as emulators are. Without this, Steam's own
labels decide: a game marked Single-player and none of the
multiplayer kinds (Multi-player, Co-op, Online PvP, Shared/Split
Screen…) is frozen, and any other keeps running under the menu,
with the pads taken from it, since stopping an online game drops it
off its server. For a game whose multiplayer is only on the couch,
such as Cuphead, which Steam marks Multi-player.

- **Type:** list of string
- **Default:** `[ ]`
- **Example:** 

  ```nix
  [
    "268910"
  ]
  ```

### `famidrive.steam.onlineGames`

Steam games, by app id, that keep running under the Guide menu even
though Steam marks them Single-player only, for one that's online
anyway.

- **Type:** list of string
- **Default:** `[ ]`

### `famidrive.steam.protonDefault`

Steam's "Enable Steam Play for all other titles" default
compatibility tool (`compatTools`' app id `"0"`): every installed
game without its own pin in `compatTools` runs under this one,
instead of Steam's own per-title choice (often Proton Experimental,
sometimes an older pinned Proton). The default is GloriousEggroll's
GE-Proton, the same build Heroic gets.

A game that needs Valve's own Proton specifically still gets it
from its own pin (`compatTools.<game> = "proton_experimental";`),
which wins over this default. `null` leaves Steam's own choice of
compatibility tool alone for every game that has no pin.

- **Type:** null or string
- **Default:** `"GE-Proton"`

### `famidrive.steam.steamInput`

Whether Steam Input stands between controllers and Steam games.
Off (the default): FamiDrive sets "Disable Steam Input" on every
installed game at the start of each session, so each game reads the
pad itself, the same as every emulator does. Games installed during
a session get it from the next one. On: Steam's own per-game
choices are left alone.

- **Type:** boolean
- **Default:** `false`

### `famidrive.steam.steamInputGames`

Games that keep Steam Input while `steamInput` is off, by name (as
Steam and ES-DE show it) or app id. For games whose own controller
support is missing or worse, such as Valve's older games, which
expect Steam Input.

- **Type:** list of string
- **Default:** `[ ]`
- **Example:** 

  ```nix
  [
    "Left 4 Dead 2"
  ]
  ```

## Other PC stores

GOG, Epic, Amazon, Battle.net, EA, Ubisoft and Humble Bundle (`lanes` has `"stores"`): what runs each one's games. Lutris's are in the Lutris system, Heroic's Epic games in the Epic system, and Heroic's GOG and Amazon games in Desktop.

### `famidrive.stores.amazon`

What runs Amazon games: `"lutris"` or `"heroic"`,
or `null` for none. Only on a console whose `lanes` has `"stores"`.

- **Type:** null or one of "lutris", "heroic"
- **Default:** `"lutris"`

### `famidrive.stores.battlenet`

What runs Battle.net games: `"lutris"`,
or `null` for none. Only on a console whose `lanes` has `"stores"`.

- **Type:** null or value "lutris" (singular enum)
- **Default:** `"lutris"`

### `famidrive.stores.ea`

What runs EA games: `"lutris"`,
or `null` for none. Only on a console whose `lanes` has `"stores"`.

- **Type:** null or value "lutris" (singular enum)
- **Default:** `"lutris"`

### `famidrive.stores.epic`

What runs Epic Games Store games: `"heroic"` or `"lutris"`,
or `null` for none. Only on a console whose `lanes` has `"stores"`.

- **Type:** null or one of "heroic", "lutris"
- **Default:** `"heroic"`

### `famidrive.stores.gog`

What runs GOG games: `"lutris"` or `"heroic"`,
or `null` for none. Only on a console whose `lanes` has `"stores"`.

- **Type:** null or one of "lutris", "heroic"
- **Default:** `"lutris"`

### `famidrive.stores.humble`

What runs Humble Bundle games: `"lutris"`,
or `null` for none. Only on a console whose `lanes` has `"stores"`.

- **Type:** null or value "lutris" (singular enum)
- **Default:** `"lutris"`

### `famidrive.stores.ubisoft`

What runs Ubisoft Connect games: `"lutris"`,
or `null` for none. Only on a console whose `lanes` has `"stores"`.

- **Type:** null or value "lutris" (singular enum)
- **Default:** `"lutris"`

## Anti-cheat

What Easy Anti-Cheat v2 on Linux needs, for Fortnite: CachyOS's signed kernel and boot menu, lockdown and the rest of its checks, on top of Secure Boot (`boot.secureBoot`).

### `famidrive.antiCheat.enable`

Set the console up for Easy Anti-Cheat v2 on Linux, which Fortnite
uses. The console then boots CachyOS's EAC kernel through CachyOS's
signed systemd-boot, both as CachyOS ships them: EAC only
accepts a boot signed with keys Epic trusts, and the console's own
Secure Boot keys aren't. systemd-boot takes Limine's place as the
boot menu, and still lists generations to roll back to.

It needs Secure Boot (`famidrive.boot.secureBoot.enable`) set up
first: rebuilding adds CachyOS's CA to the firmware's db with
the console's own keys, beside them. It also turns on what else EAC
checks for: kernel lockdown at "integrity", module signatures
enforced, the BPF LSM, kexec loading off, the IOMMU translating
(not passing through), Flatpak (EAC's installer gets out of the
game's sandbox through it) and nix-ld (its service is a plain
Linux program). Kernel modules from outside the kernel don't
load, so xpadneo is off (Xbox pads over Bluetooth use the
kernel's own driver) and the Xbox Wireless Adapter can't be used.
Lockdown also blocks hibernation.

EAC's service is installed once by hand, as root:
`sudo famidrive-anticheat-install` over SSH, then launch Fortnite.
The steps are in INSTALLATION.md, under "Fortnite".

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

## Media

Video apps in ES-DE's Media system.

### `famidrive.media.jellyfin.enable`

Whether to enable Jellyfin MPV Shim as a Media entry in ES-DE.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.media.jellyfin.server`

Public Jellyfin hostname, the same from every console on or off the LAN.
Pre-filled into the shim's sign-in form (a small patch in the flake
overlay), so first launch is just "Use Quick Connect" and a code. The
shim keeps its own login token afterwards; nothing secret is here.

- **Type:** null or string
- **Default:** `null`

### `famidrive.media.kodi.addons`

More Kodi add-ons from nixpkgs' kodiPackages, for every player.
JellyCon (Jellyfin), controller support, inputstream.adaptive
and Up Next are always there.

- **Type:** function that evaluates to a(n) list of package
- **Default:** `p: [ ]`
- **Example:** `p: [ p.a4ksubtitles p.sendtokodi p.pvr-hdhomerun ]`

### `famidrive.media.kodi.enable`

Whether to enable Kodi as a Media entry in ES-DE, with Jellyfin through JellyCon
(movies, shows, music and live TV), already pointed at
`endpoints.jellyfin` when that's set.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.media.kodi.sources`

This console's own media folders, in every player's Kodi library:
named sources, set to their content with Kodi's TMDB scrapers,
and scanned each time Kodi starts, so new files turn up on their
own. A folder that isn't there (an unplugged drive) is skipped.

Mount the drive in the host's config, readable by every player,
and with `nofail` so the console still boots without it:

    fileSystems."/media" = {
      device = "/dev/disk/by-label/media";
      options = [ "nofail" "x-systemd.automount" ];
    };

(exFAT and NTFS drives also need `uid`/`gid`/`umask` options,
since they have no Linux permissions of their own.)

- **Type:** attribute set of (submodule)
- **Default:** `{ }`
- **Example:** 

  ```nix
  {
    Movies = {
      content = "movies";
      path = "/media/movies";
    };
    "TV Shows" = {
      content = "tvshows";
      path = "/media/tv";
    };
  }
  ```

### `famidrive.media.kodi.sources.<name>.content`

What the folder holds, so Kodi knows how to scan it (its "Set content").

- **Type:** one of "movies", "tvshows"
- **Default:** none; required when used

### `famidrive.media.kodi.sources.<name>.path`

A folder on this console, usually on an external drive the host mounts.

- **Type:** string
- **Default:** none; required when used
- **Example:** `"/media/movies"`

## Clone Hero

Clone Hero, in the Desktop system.

### `famidrive.cloneHero.audioOffset`

Clone Hero's audio calibration in milliseconds, the same for every
player: it belongs to the TV and speakers, not the person. null
leaves each player's own (Settings → Calibration).

- **Type:** null or signed integer
- **Default:** `null`
- **Example:** `200`

### `famidrive.cloneHero.enable`

Whether to enable Clone Hero, in ES-DE's Desktop system.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.cloneHero.guestProfiles`

Clone Hero profiles named "Guest 1", "Guest 2", ... next to one for
each player, so friends can jump in on another instrument with a
profile of their own.

- **Type:** integer between 0 and 8 (both inclusive)
- **Default:** `3`

### `famidrive.cloneHero.onlyListed`

Remove charts from the managed library that are no longer listed.
Songs added by hand go in `clonehero/local` on the library disk
(dataDir), which is never touched.

- **Type:** boolean
- **Default:** `true`

### `famidrive.cloneHero.romm.entry`

The RomM entry each player's Clone Hero scores and profiles are
saved under, by name. RomM keeps saves only for games in its
library, so add one by hand, with "Add Physical Game" (no file
needed). null keeps scores on this console only.

- **Type:** null or string
- **Default:** `"Clone Hero"`

### `famidrive.cloneHero.sharedBindings`

Controller bindings are the console's: when anyone binds a guitar (or
rebinds one) and exits Clone Hero, every player gets the same
bindings the next time it starts. They're kept on the library disk
(clonehero/bindings). false leaves each player's own.

- **Type:** boolean
- **Default:** `true`

### `famidrive.cloneHero.songs`

Charts for every player on this console, in Clone Hero and in YARG
(`famidrive.yarg`), by name (the file's name) and
Chorus Encore md5 (enchor.us: a chart's download is
files.enchor.us/<md5>.sng). Downloaded to the library disk at boot
and whenever this list changes. A changed md5 downloads again.

- **Type:** attribute set of string
- **Default:** `{ }`
- **Example:** 

  ```nix
  {
    "AFI - Miss Murder" = "05185565cb931978c11de73d3048206e";
  }
  ```

### `famidrive.cloneHero.videoOffset`

Clone Hero's video calibration in milliseconds, the same for every player. null leaves each player's own.

- **Type:** null or signed integer
- **Default:** `null`

## YARG

YARG (Yet Another Rhythm Game), in the Desktop system, playing the same songs as Clone Hero.

### `famidrive.yarg.enable`

Whether to enable YARG (Yet Another Rhythm Game), in ES-DE's Desktop system: guitar,
bass, drums, keys and vocals, with the console's Clone Hero songs
(`cloneHero.songs`).

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.yarg.romm.entry`

The RomM entry each player's YARG scores and profiles are saved
under, by name. RomM keeps saves only for games in its library, so
add one by hand, with "Add Physical Game" (no file needed), as for
Clone Hero. null keeps scores on this console only.

- **Type:** null or string
- **Default:** `"YARG"`

## osu!

osu! (lazer), in the Desktop system.

### `famidrive.osu.enable`

Whether to enable osu! (lazer), in ES-DE's Desktop system, played with a mouse, a pen
tablet or a touchscreen, and a keyboard. Pen tablets work through
osu!'s built-in OpenTabletDriver.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

## Tux games

Free games starring Tux, in the Desktop system: SuperTuxKart, SuperTux, SuperTux Party, SuperTux Advance, Extreme Tux Racer and Tux Paint.

### `famidrive.extremeTuxRacer.enable`

Whether to enable Extreme Tux Racer, in ES-DE's Desktop system.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.superTux.enable`

Whether to enable SuperTux, in ES-DE's Desktop system.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.superTuxAdvance.enable`

Whether to enable SuperTux Advance, in ES-DE's Desktop system.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.superTuxKart.enable`

Whether to enable SuperTuxKart, in ES-DE's Desktop system.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.superTuxParty.enable`

Whether to enable SuperTux Party, in ES-DE's Desktop system.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.tuxPaint.enable`

Whether to enable Tux Paint, in ES-DE's Desktop system.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

## Miis

Miis, made in each console's own editor and synced with RomM.

### `famidrive.miis.wii.enable`

Whether to enable Wii Miis: the Mii Channel in ES-DE's Wii list, and each player's
Miis synced with RomM, as the save of the Mii Channel's RomM entry
(`miis.wii.romm.entry`). The Mii Channel itself comes from the
owner's own Wii: it has to be installed in Dolphin's Wii NAND, with
the Wii System Menu.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.miis.wii.romm.entry`

The RomM entry each player's Wii Miis are saved under, by name.
Add it to RomM by hand, on the Wii platform, with "Add Physical
Game" (it needs no file). null keeps Miis on this console only.

- **Type:** null or string
- **Default:** `"Mii Channel"`

## Space Cadet Pinball

3D Pinball Space Cadet, in the Ports system, playing your own copy of the game's files.

### `famidrive.spaceCadetPinball.enable`

Whether to enable 3D Pinball Space Cadet, in ES-DE's Ports system. It plays your own
copy of the game's files (from Windows), copied into
`space-cadet-pinball/` on the library disk: PINBALL.DAT, PINBALL.MID,
the .WAV sounds and the rest of the game's folder.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

## Minecraft

Minecraft through Prism Launcher, in the Desktop system (`lanes` has `"minecraft"`).

### `famidrive.minecraft.instances`

Prism Launcher instances this console comes with, by the name ES-DE shows.
Instances not listed here are left alone.

- **Type:** attribute set of (submodule)
- **Default:** `{ }`
- **Example:** 

  ```nix
  {
    "Friends Server" = {
      minecraft = "26.2";
      servers = [ { name = "Friends"; address = "mc.example.org"; } ];
      join = "mc.example.org";
    };
  }
  ```

### `famidrive.minecraft.instances.<name>.controller`

Play with a controller: adds Controlify (and Fabric API and
YACL, which it needs). Needs Fabric, and a Minecraft version
FamiDrive has these pinned for.

- **Type:** boolean
- **Default:** `true`

### `famidrive.minecraft.instances.<name>.fabricLoader`

Fabric Loader version, or null for vanilla Minecraft (no mods).

- **Type:** null or string
- **Default:** `"0.20.1"` when `controller` is on, else `null`

### `famidrive.minecraft.instances.<name>.java`

Java to run it with. Minecraft 26 needs 25; older versions want older ones (1.20.5 to 1.21: jdk21).

- **Type:** package
- **Default:** `pkgs.jdk25`

### `famidrive.minecraft.instances.<name>.join`

A server to join straight from launch, skipping the title screen:
picking the instance in ES-DE drops you into that server.

- **Type:** null or string
- **Default:** `null`
- **Example:** `"mc.example.org"`

### `famidrive.minecraft.instances.<name>.memory`

Most memory Minecraft may use, in MiB. null: Prism's setting.

- **Type:** null or (positive integer, meaning >0)
- **Default:** `null`
- **Example:** `6144`

### `famidrive.minecraft.instances.<name>.minecraft`

Minecraft version.

- **Type:** string
- **Default:** none; required when used
- **Example:** `"26.2"`

### `famidrive.minecraft.instances.<name>.mods`

More mod jars. Mods added by hand in Prism stay as well.

- **Type:** list of absolute path
- **Default:** `[ ]`
- **Example:** `[ (pkgs.fetchurl { name = "sodium.jar"; url = "…"; sha512 = "…"; }) ]`

### `famidrive.minecraft.instances.<name>.players`

The players (`famidrive.players`) who get this instance. Each
plays with their own Microsoft account, signed in once in their
own Prism. A player no longer listed loses the instance from
their Desktop; it's moved aside, worlds and all, not deleted.

- **Type:** list of string
- **Default:** every player (not the guest)
- **Example:** 

  ```nix
  [
    "alice"
  ]
  ```

### `famidrive.minecraft.instances.<name>.servers`

Servers in the multiplayer list. Servers added in-game stay.

- **Type:** list of (submodule)
- **Default:** `[ ]`

### `famidrive.minecraft.instances.<name>.servers.*.address`

- **Type:** string
- **Default:** none; required when used
- **Example:** `"mc.example.org"`

### `famidrive.minecraft.instances.<name>.servers.*.name`

- **Type:** string
- **Default:** none; required when used

## PC saves

Syncing PC games' saves that Steam Cloud doesn't.

### `famidrive.pcSaves.folders`

Per-game PC save dirs to sync, name -> path. No auto-discovery yet:
PC games keep saves wherever they want (Proton prefix, Documents/, ...),
so this is hand-listed for now.

- **Type:** attribute set of string
- **Default:** `{ }`
- **Example:** 

  ```nix
  {
    cyberpunk = "~/Games/gog/Cyberpunk 2077/saves";
  }
  ```

### `famidrive.pcSaves.peers`

Syncthing device IDs of the owner's other devices (server-side copy included).

- **Type:** attribute set of string
- **Default:** `{ }`

## Online play

Emulator netplay, through the servers in Servers.

### `famidrive.online.enable`

Whether to enable online play for this console's emulators.

- **Type:** boolean
- **Default:** `false`
- **Example:** `true`

### `famidrive.online.ps3.enable`

PS3 online through RPCN, RPCS3's stand-in for the PlayStation
Network, on its own: each player signed in to their RPCN account
(their sops secret `<name>/rpcn`) on the server in
`endpoints.rpcn`. See docs/Online-Play/PS3.md.

- **Type:** boolean
- **Default:** `config.famidrive.online.enable`

## File sharing

Each player's home folder on the network (SMB), for changing the menu's music or copying recordings off from another computer.

### `famidrive.smb.enable`

Each player's home folder on the network over SMB, to change
the files in it from another computer: the menu's music in
`ES-DE/music` (played from the next session on), or recordings
in `Recordings`. The console shows up by its hostname under Network
in a Mac's Finder and in Windows' Network. A player signs in as
their Linux account, with their SMB password
(`players.<name>.smb.passwordFile`, or `sudo smbpasswd -a <user>`
on the console once). The guest can't sign in. Off: no file sharing.

- **Type:** boolean
- **Default:** `true`

## API and web client

The console's REST API, and the web client it serves to phones and computers on the home network, paired with a code shown on the TV.

### `famidrive.api.enable`

The console's REST API, and the web client it serves: open
`https://<console>:<port>` on a phone or computer on the home
network, and pair it with a code the console shows on the TV.
It shows what's on the TV, the controllers and their batteries,
how full the disks are, the console's updates (NixOS
generations) and the devices paired with it. Only reading for now: nothing it does changes
the console. The API is under `/api/v1/`, with its OpenAPI spec
at `/api/v1/openapi.json`.

- **Type:** boolean
- **Default:** `false`

### `famidrive.api.https`

Serve over HTTPS, with a certificate the console makes for itself
on first start, so pairing tokens don't cross the network in the
clear. A browser warns once about a certificate it doesn't know.
Off: plain HTTP, for a host that puts its own HTTPS in front.

- **Type:** boolean
- **Default:** `true`

### `famidrive.api.listenAddress`

The address to listen on. Every address by default; the
firewall (`openFirewall`) decides who can reach it.

- **Type:** string
- **Default:** `"0.0.0.0"`
- **Example:** `"192.168.1.20"`

### `famidrive.api.openFirewall`

Open `port` in the firewall, so other devices on the network can
reach it. Off: only the console itself, or a tunnel the host sets
up (Tailscale, a VPN). FamiDrive never relays it.

- **Type:** boolean
- **Default:** `true`

### `famidrive.api.port`

The port the API and the web client are on.

- **Type:** 16 bit unsigned integer; between 0 and 65535 (both inclusive)
- **Default:** `8443`

## Systems

The systems in ES-DE's menu. FamiDrive fills these in for every console it supports; a host rarely sets them.

### `famidrive.dolphin.internalResolution`

Dolphin's internal rendering resolution (GameCube and Wii), as a
multiple of the native 640x528: `0` auto-matches the window size,
`1` is native, `6` is roughly 4K. Set once here rather than in
Dolphin's own settings, which `lockKeys` resets on every rebuild.

- **Type:** integer between 0 and 12 (both inclusive)
- **Default:** `1`

### `famidrive.systems`

The systems in ES-DE's menu, by ES-DE's folder name for them. Every
console FamiDrive supports is already here (with the `roms` lane);
set one's fields to change it, or add a system of your own.

- **Type:** attribute set of (submodule)
- **Default:** `{ }`

### `famidrive.systems.<name>.after`

Shell run just after the command, outside it. Quitting (Select +
Start) ends the command's whole process group, so anything that
must still happen after a quit (pushing a save) goes here, never
in the command.

- **Type:** strings concatenated with "\n"
- **Default:** `""`

### `famidrive.systems.<name>.before`

Shell run just before the command, outside it.

- **Type:** strings concatenated with "\n"
- **Default:** `""`

### `famidrive.systems.<name>.command`

The emulator's command line. `$ROM` is replaced with the game's path.

- **Type:** string
- **Default:** none; required when used

### `famidrive.systems.<name>.contentCategories`

RomM file categories (its subfolders) pulled along with the game
into its folder, such as a Switch game's `update` and `dlc`.

- **Type:** list of string
- **Default:** `[ ]`

### `famidrive.systems.<name>.emulator`

The emulator's name, sent to RomM with each save so its web UI shows what made it.

- **Type:** null or string
- **Default:** `null`

### `famidrive.systems.<name>.extensions`

File extensions ES-DE lists as games for this system, with the dot.

- **Type:** list of string
- **Default:** `[ ]`

### `famidrive.systems.<name>.firmwareDir`

The folder under the library's `firmware/` this system's firmware
goes to. null: the RomM platform. RetroArch systems share
`retroarch`.

- **Type:** null or string
- **Default:** `null`

### `famidrive.systems.<name>.fullname`

The system's name in ES-DE's menu.

- **Type:** string
- **Default:** none; required when used

### `famidrive.systems.<name>.guideMenu`

What the Guide menu does with the game while it's open:
`freeze` stops it, so it's paused, whatever menu of its own was
open staying as it was (an emulator, an offline game); `block`
leaves it running and only takes the pads from it (a game that
may be online, where stopping it would drop it off its server).

- **Type:** one of "freeze", "block"
- **Default:** `"freeze"`

### `famidrive.systems.<name>.platform`

ES-DE's platform for it, which picks its scraper.

- **Type:** string
- **Default:** `"pc"`

### `famidrive.systems.<name>.rommPlatform`

The RomM platform (its slug) this system's games come from. null: not from RomM.

- **Type:** null or string
- **Default:** `null`

### `famidrive.systems.<name>.saveLayout`

Where the emulator keeps saves and how a game maps to its save,
for the RomM agent: `{ kind; root; }`, with a kind the agent
knows (`dolphin-gci-folder`, `eden-title-id`, `retroarch-srm`, ...).

- **Type:** null or (attribute set)
- **Default:** `null`

### `famidrive.systems.<name>.saveSync`

Pull each game's save from RomM before it starts and push it back after.

- **Type:** boolean
- **Default:** `false`

### `famidrive.systems.<name>.sortName`

Where it sits in ES-DE's system list, which is otherwise by full name. Never shown. null: the full name.

- **Type:** null or string
- **Default:** `null`

### `famidrive.systems.<name>.theme`

The ES-DE theme folder for its logo and art. null: the platform's.

- **Type:** null or string
- **Default:** `null`

## Everything else

### `famidrive.networkSettings`

Wi-Fi and Ethernet in Settings: an entry for each Wi-Fi network in
range (launch it to join; a password is typed in ES-DE's game-info
editor as the entry's Sort name), one to forget each remembered
network, and one per wired port that shows its state. Needs
NetworkManager (`networking.networkmanager.enable`).

- **Type:** boolean
- **Default:** `true`

### `famidrive.overlays.performance.enable`

MangoHud's performance overlay (frame rate, frame times, CPU and
GPU load and temperatures) over every game and the menu, through
gamescope's `--mangoapp`. Takes effect at the player's next
session.

- **Type:** boolean
- **Default:** `false`

### `famidrive.overlays.performance.layout`

`"column"`: one stat under another. `"row"`: all of them on one
line, a bar along the edge it's placed at.

- **Type:** one of "column", "row"
- **Default:** `"column"`

### `famidrive.overlays.performance.position`

Where the performance overlay shows up.

- **Type:** one of "top-left", "top-center", "top-right", "middle-left", "middle-right", "bottom-left", "bottom-center", "bottom-right"
- **Default:** `"middle-left"`

### `famidrive.overlays.performance.settings`

Any other MangoHud setting, by its name in MangoHud.conf, over
FamiDrive's: `true` turns one on, `false` off, anything else is
its value. For example `{ font_size = 20; background_alpha = 0.2; }`.

- **Type:** attribute set of (boolean or signed integer or floating point number or string)
- **Default:** `{ }`

### `famidrive.overlays.performance.show`

What it shows, in this order: `"fps"` (frame rate), `"frametime"`
(frame time, and its graph), `"cpu"` and `"gpu"` (load, in
percent), `"cpu_temp"` and `"gpu_temp"`, `"ram"` and `"vram"`
(memory and graphics memory in use).

- **Type:** list of (one of "cpu", "cpu_temp", "fps", "frametime", "gpu", "gpu_temp", "ram", "vram")
- **Default:** 

  ```nix
  [
    "fps"
    "frametime"
    "gpu"
    "gpu_temp"
    "cpu"
    "cpu_temp"
    "ram"
    "vram"
  ]
  ```

### `famidrive.overlays.toasts.hide`

Kinds of toast not to show: `"notice"` (a save uploaded and the
like), `"alert"` (something went wrong), `"progress"` (downloads
and other background work), `"achievement"` (RetroAchievements
unlocks). Toasts are always on; this is how to quiet some.

- **Type:** list of (one of "notice", "alert", "progress", "achievement")
- **Default:** `[ ]`

### `famidrive.overlays.toasts.position`

Where toasts show up.

- **Type:** one of "top-left", "top-center", "top-right", "middle-left", "middle-right", "bottom-left", "bottom-center", "bottom-right"
- **Default:** `"bottom-right"`

### `famidrive.overlays.voice.enable`

A panel over the game or menu with who's in the player's voice
channel and who's talking. Not drawn yet: turning this on saves
the setting, nothing more, until #168's overlay daemon exists.

- **Type:** boolean
- **Default:** `false`

### `famidrive.overlays.voice.hideWhenIdle`

Hidden entirely when nobody's talking.

- **Type:** boolean
- **Default:** `true`

### `famidrive.overlays.voice.position`

Where it shows up.

- **Type:** one of "top-left", "top-center", "top-right", "middle-left", "middle-right", "bottom-left", "bottom-center", "bottom-right"
- **Default:** `"top-right"`

### `famidrive.overlays.voice.show`

What it shows: `"members"` (everyone in the channel),
`"speaking"` (whoever's talking right now), `"self"` (the
player's own mute and deafen state).

- **Type:** list of (one of "members", "speaking", "self")
- **Default:** 

  ```nix
  [
    "speaking"
  ]
  ```

### `famidrive.recordings`

Screen recording from the Guide menu: "Start recording" counts
down from 3, then records what's on the TV, with its sound, until
"Stop recording". Each recording goes in the player's own
`~/Recordings` as an MP4 named by when it started, and the
Recordings system in ES-DE lists them to watch. Off: no menu entry
and no Recordings system; recordings already made stay in
`~/Recordings`.

- **Type:** boolean
- **Default:** `true`
