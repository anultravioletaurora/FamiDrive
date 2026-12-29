# Gotchas

Things that cost a debugging session to find. If you add one, put it
next to the code it's about as a comment too.

## RomM

Found against RomM 5.3:

- **The ROM list omits nested files.** For a ROM with
  `has_nested_single_file`, `GET /roms` sends `files: []`. Fetch
  `GET /roms/{id}` to get the real file list.
- **File extensions:** use RomM's `fs_extension`, not the file name's
  suffix. "Super Smash Bros. Melee" has a dot in its name.
- **Multi-file ROMs** come as a folder. RomM offers an `.m3u` for them,
  but FamiDrive links to the folder's largest top-level file that has
  one of the system's extensions, and writes `noload.txt` inside the
  folder.
- **GameCube and Wii game IDs** come back as 4 hex-encoded characters.
  Decode them, then complete the ID from the disc itself with
  `dolphin-tool header` (`Game ID: GMPE01`). Reuse a stored ID only if
  it's complete.
- **Timestamps:** compare them as parsed datetimes (`same_time`). As
  strings, the timezone formats differ and every save looks like a
  conflict.
- **Save history:**
  - Uploads pass `autocleanup=true&autocleanup_limit=N`. RomM prunes per
    user, ROM and slot.
  - Conflict copies go to their own slot, once per version
    (`conflict_pushed`). Without that, the console uploaded a copy every 15
    minutes.
- **Renames:** a renamed ROM gets a new key in `saves.json`. `my_state`
  carries the old key's sync history over. Without it, the next push is
  a false conflict.
- **RomM hashes what's inside an archive,** not the archive (a zipped
  ROM then matches its known checksums). Zips are checked by size.
- **RomM has no hashes for Switch files,** and its file names carry no
  title IDs. Switch content is fetched file by file (`file_ids`) and
  checked by size.
- **A folder with extras:** RomM serves the whole folder as one zip
  unless asked for one file (`/roms/{id}/content/<file>?file_ids=<id>`).
- **RomM's file categories are its subfolder names:** `game`, `update`,
  `dlc`, `mod`, `hack`, `manual`, and so on. FamiDrive uses `update` and
  `dlc` (Switch, `contentCategories`), `mod` zips with Dolphin textures
  (texture packs), and leaves `hack` to #44.
- **RomM's `path_cover_large` can 404** (a cover it has no file for).
  Its `url_cover` is the fallback.
- **Pulls hash once:** `hashes.json` keeps each file's sha1 by size and
  mtime. Without it, every pull re-read the whole library.
- **Tokens need write scopes** for save upload. A read-only token pulls
  fine and then fails on push.

## Eden (Switch)

- **`profiles.dat` layout:** a 0x10-byte header, then 8 users of 0xC8
  bytes each.
- **Save folders** are named after the user's 128-bit ID, as
  `{hi:016X}{lo:016X}`.
- **The active profile** is `current_user` in Eden's settings.
- **New profiles:** FamiDrive derives a new profile's ID from the RomM
  owner, so the same player gets the same ID on every console.
- **Device saves:** some games keep their save on the console, not in a
  profile (Animal Crossing's island, part of Mario Kart 8's), under the
  all-zero user. They sync as they are.
- **Updates and DLC:** Eden loads them from a deep-scanned game folder
  (`ext_content_from_game_dirs`), so nothing is installed per player
  (`romm-agent eden-gamedir`).
- **Title IDs:** from a ticket's name in the NSP, else from the NCA
  headers, decrypted with the player's `header_key`. Read the file's
  contents, not its extension: one "NSP" was an XCI.
- **Learn-by-diff on Eden** must look two levels down: the top level is a
  whole profile, every game's saves.
- **Migrating saves:** "newest wins" is wrong when the game has just
  created a fresh, empty save. Check the contents (Tomodachi Life's
  played save had photos and creations; Smash's Mii numbers show how far
  it was played).
- **Save archives** store the profile folder as `@profile`, and the
  hashes are computed over the archived paths, not the local ones.
- **Eden can't run Skyline plugins** (like yuzu). A Skyline mod (HewDraw
  Remix) crashes the game about 4 s in, so those mods are left out of
  Eden and their games go to Ryujinx (`switch.ryujinx.games`).
- **Eden keeps installed firmware as one folder per NCA**
  (`registered/<id>.nca/00`, `01`, ...), not as files.

## Ryujinx (Ryubing 1.3.3)

- **`--no-gui` skips Ryujinx's game list scan,** and the scan is what
  finds updates and DLC. FamiDrive writes `games/<title id>/updates.json`
  (`selected`, `paths`) and `dlc.json` (each NSP with its content NCAs
  by `/name.nca` and decimal title ID) itself, before each launch.
- **Controller IDs:** `<n>-<SDL GUID as a .NET Guid>`, with the first 4
  digits (SDL's name checksum) replaced by `0000`, as 1.3.3's
  `SDL2GamepadDriver.GenerateGamepadId` does. Older Ryujinx code didn't
  zero them.
- **Ryujinx loads its own bundled libSDL2**
  (`lib/ryubing/runtimes/linux-x64/native/`), not the system's
  sdl2-compat. Enumerate pads through that one: the system's sees them
  differently, and inside the TV session it found none. The bundled one
  doesn't see the official GameCube adapter.
- **Save folders** are numbered (`bis/user/save/<n>/0`, committed copy);
  each one's `ExtraData0` starts with the title ID, little-endian.
  FamiDrive bridges a game's save through Eden's folder before and after
  each launch, so RomM syncs from one place.
- **Its log is the debugger:** `~/.config/Ryujinx/Logs/`. A guest crash
  shows as `InvalidAccessHandler` with a register dump; `Hid Remap: No
  matching controllers found` means the input IDs are wrong;
  `Using Firmware Version:` with nothing after it means no firmware.
- **Skyline logs over TCP** on `127.0.0.1:6969` (Ryujinx uses the host's
  network). Connect as soon as it opens (about 3 s in) to see which
  plugins loaded. HDR 0.49.11's ARCropolis needs Smash 13.0.4 exactly
  ("cannot currently run on a Smash version other than 13.0.4").

## ES-DE

- **ES-DE 3.5 runs from its AppImage, inside a bubblewrap sandbox with
  its own `/etc`.** Every game it launches inherits that `/etc`. Anything
  a launch reads from `/etc` has to be bound in through
  `extraBwrapArgs`, which is how `/etc/famidrive` gets there.
- **ES-DE 3.5 has no menu music.** FamiDrive plays it with mpv over an
  IPC socket, and gamescope-fg pauses it while a game has focus.
- **`ROMDirectory` is per player:** `~/.local/share/famidrive/roms`.
  - Shared systems in it are symlinks into `dataDir/roms`.
  - Per-player lanes (Steam, GOG, Minecraft, settings, media, ports) are
    real folders.
- **Quitting ES-DE ends the session.** `ShowQuitMenu` is on, and quitting
  runs `famidrive-end-session`, which takes you back to "Who's playing?".
- **ES-DE reads launch commands once, at start.** Its commands name
  `/run/current-system/sw/bin/famidrive-launch`, never a store path, so
  a switch reaches the next launch without restarting ES-DE (#82). A
  store path there would keep the running ES-DE on the previous build's
  hooks. Adding or removing a system still needs ES-DE restarted (Quit
  ES-DE, pick the player again), since the system list itself is read
  once.

## gamescope and the TV

- **Drawing with pygame under HDR:** gamescope's surface is 10 bits per
  channel, and anti-aliased text drawn straight onto it turns into
  blocks. Draw on a 32-bit surface and blit that to the screen.
- **gamescope-fg decides which window is the game.**
  - Steam runs install scripts (`SteamLaunch AppId=N Install=1`, such as
    the EA app) before the game. Their windows are tagged as the game by
    process ancestry, so they aren't hidden.
  - The game's own launcher is matched with `AppId=N( --|$)`.
  - A game can leave its launcher's process tree. Found on the first
    console 2026-12-04: Fortnite, through Heroic, umu and pressure-vessel,
    lost its parent and was adopted by gamescope's reaper, outside the
    launcher's session. Its window went unlabelled (the status screen
    stayed over it) and Select + Start closed Heroic but not the game.
    So each launch carries `FAMIDRIVE_LAUNCH` in its environment, which
    Wine and the containers pass down, and gamescope-fg and
    famidrive-quit both look for it (`famidrive-game.mark`).

- **gamescope has two overlay layers, and shows one window on each.**
  The external overlay (`GAMESCOPE_EXTERNAL_OVERLAY`) is MangoHud's
  (mangoapp). The Steam overlay (`STEAM_OVERLAY`) is unused in a FamiDrive
  session (Steam runs hidden, without its gamepad UI), so toasts draw
  there. A second window on the same layer hides the first. Both are
  drawn over the focused app without focusing it. famidrive-toast's
  window is full-screen and 32-bit; it writes premultiplied BGRA with
  `put_image`, in chunks under the X server's request limit.
- **gamescope needs CAP_SYS_NICE, and its children mustn't have it.**
  Without it ("No CAP_SYS_NICE, falling back to regular-priority
  compute" in session.log), its compositing waits behind the game's GPU
  work. That shows while recording: each frame of the PipeWire stream
  is a composite that gamescope waits for. bubblewrap won't run with
  capabilities, so the session drops them (`setpriv`, session.nix). To
  check, `grep Cap /proc/<pid>/status` of gamescope and of ES-DE.
- **gamescope's `--mangoapp` starts MangoHud hidden.** It gives mangoapp
  a temporary config (`$MANGOHUD_CONFIGFILE`) that says `no_display`, for
  Steam's quick-access menu to fill in. The session copies the player's
  MangoHud.conf into it before Steam starts, and starts Steam without
  `STEAM_USE_MANGOAPP` so Steam never writes it back.
- **Checking how a toast looks without the TV:** run the daemon under
  `xvfb-run` with `FAMIDRIVE_TOAST_SNAPSHOT=<dir>` and
  `FAMIDRIVE_TOAST_NO_SHARED=1` (or a test daemon would answer for the
  player on the shared socket, as one did on 2026-10-07); each toast is saved
  there as a PNG with its transparency. Screenshots of the X window lose
  the alpha.

- **RetroAchievements unlocks are read from RetroArch's log.** RetroArch
  runs with `--verbose --log-file $XDG_RUNTIME_DIR/famidrive-retroarch.log`;
  rcheevos logs `Identified game: <id> "<title>"` and `Awarding
  achievement <id>: <title>`. famidrive-cheevos looks the achievement's
  description and points up with the player's token (`r=patch`).
  RetroArch's own unlock pop-up is off (`cheevos_visibility_unlock`).
  Its default for `cheevos_hardcore_mode_enable` is true; FamiDrive sets
  it from the player's `hardcore`.

- **Heroic sends no notifications under gamescope.** It takes
  `XDG_CURRENT_DESKTOP=gamescope` (which gamescope sets) for a Steam Deck
  in Game Mode. FamiDrive starts it with `XDG_CURRENT_DESKTOP=FamiDrive`.
  The toast daemon owns `org.freedesktop.Notifications` on the session
  bus, so those notifications become toasts.
- **GOG achievements come through Comet**, which Heroic starts beside
  each GOG game and logs to `~/.local/state/Heroic/logs/runners/comet.log`.
  Its "Unlocking achievement" lines are read; names, descriptions and
  icons come from Comet's `gameplay.db`. The exact line and the
  database's location were read from Comet 0.2.0's binary, not a real
  unlock yet.

- **Controller pop-ups are FamiDrive's.** ES-DE's `InputDeviceNotifications`
  is off; the toast daemon watches `/sys/class/input/js*` (and batteries
  with scope `Device`) and toasts changes, in a session and on "Who's
  playing?" (the greeter has no runtime folder, so its socket is in /tmp).
  Dolphin, Eden, Cemu and Ryujinx bind pads at launch, so a pad that
  appears mid-game needs the game restarted; the disconnect toast says so.

## Steam

- **Steam Input is off per game**, written into `localconfig.vdf` at
  session start. That file has two `apps` blocks, and the right one is
  the top-level one.
- **A launch counts as started only when Steam's log says so**
  (`console_log.txt`). Install scripts run through the same launcher
  process first.
- **Steam loses a launch it's asked for while updating itself.** It takes
  the `-applaunch`, then restarts with the arguments it was first started
  with. `bootstrap_log.txt` shows the update, and `console_log.txt` the
  new client's own start (an `ExecCommandLine` with
  `-srt-logger-opened`). gamescope-fg reads both and asks again
  (`steam-client.sh`).
- **The app manifest's `BytesDownloaded` isn't live.** It can sit at 0
  for a whole download. Measure `steamapps/downloading/<appid>` against
  `BytesToStage` instead, and use `content_log.txt` for the real speed.
- **A full disk pauses Steam's queue for good.** Downloads that hit
  "Disk write failure" are marked paused (`StateFlags` 1538) and only
  resume when someone resumes them (the phone app's download queue).
- **Stopping and starting Steam by hand:** stop it by its exact process
  (`ps -C steam`), and start it again as the session does
  (`steam -silent`) with the session's environment (copy it from the
  ES-DE wrapper's `/proc/<pid>/environ`), or games launched later miss
  gamescope's variables.
- **`CompatToolMapping` priorities matter.** A game's own forced tool is
  250, Valve's mappings (Steam Linux Runtime for a native game) are 90,
  and "all other titles" (app id `"0"`) is 75. A `"0"` above 90 wins
  over Valve's too. Steam then treats native games and its own runtimes
  as Windows apps and swaps their depots. Steam Linux Runtime 4.0 has
  only a Linux depot, so its files get deleted while its manifest still
  says "Fully Installed". Every Proton built on it then fails with
  `AppError_51`. `compat_log.txt` shows `"Steam Linux Runtime 4.0"
  unsupported version 0`, and `content_log.txt` shows `removed depots`.
  To fix it, remove `appmanifest_4183110.acf` and
  `common/SteamLinuxRuntime_4` with Steam closed, and Steam reinstalls
  it. Found on the first console 2026-10-13 (#209, #212).
- **GTA V on Steam is two apps:** Legacy (271590) and Enhanced (3240220),
  each with its own install folder.

## Audio

- **Switching players left a dummy sink.** The previous player's
  WirePlumber kept the device, so with more than one player each session
  restarts WirePlumber at start.
- **New players get WirePlumber's default volume, which was quieter.**
  FamiDrive sets a new player's default sink volume to 1.0.

## Controllers

- **The 8BitDo 2.4 GHz dongle shows up as three devices:** a pad, a
  keyboard and a mouse. Anything that scans for pads has to skip the
  last two.
- **Dolphin tells identical pads apart by connection order**
  (`SDL/<n>/<name>`).
- **A bad USB hub looks like a bad controller.** The kernel logs
  "Cannot enable" for the port. Try another hub before debugging the
  device. A dying pad looks the same: an Afterglow wired pad dropped off
  USB every few seconds (`error -71`) and never sent a press.
- **Button names on `hid-generic` pads mean nothing.** With no driver of
  its own, the kernel names a pad's buttons in order from BTN_SOUTH. On
  a Razer Raiju Tournament Edition, "BTN_SELECT" and "BTN_START" were
  the stick clicks. ES-DE and the emulators were fine (SDL knows the pad
  by its USB ID); famidrive-quit, reading evdev, wasn't, until it looked
  pads up in SDL's controller database (#130).
- **"Works in ES-DE, not in games" means SDL's HID drivers.** ES-DE and
  Minecraft run with them off (`SDL_JOYSTICK_HIDAPI=0`); the picker,
  Steam, Wine and the emulators don't. An Elite Series 2 under xpadneo
  did nothing in any of the latter until SDL's Xbox driver was turned
  off (`SDL_JOYSTICK_HIDAPI_XBOX=0`, session.nix). Compare the two with
  the same pad before suspecting the game.
- **Toasts once stayed on screen, faded,** on the second console after a
  pad was unplugged and plugged back in mid-game, until a reboot. They
  were on a capture card's picture but not in gamescope's screenshot.
  Not reproduced since. If it happens again, read the toast window's
  pixels (console-testing.md) before anyone restarts.
- **Without xone, the Xbox Wireless Adapter is a Wi-Fi card.** It's a
  MediaTek chip, so `mt76x2u` takes it (an extra `wlp…` interface) and
  no pad ever pairs. xone blocks `mt76x2u`. Under `famidrive.antiCheat`
  xone can't load, so that's what the first console showed (2026-12-25).
- **xone 0.5.8 doesn't build on Linux 7.4,** and nixpkgs still had it
  in 2026-12, so FamiDrive builds 0.6.1 itself (controllers.nix). From
  0.6.0 on, the adapter no longer starts pairing when it's plugged in:
  press its button first.

See [CONTROLLERS.md](../docs/CONTROLLERS.md) for per-controller results.

## Clone Hero

- **Clone Hero 1.1 keeps its data in two places.** Scores
  (`scoredata.bin`, `scoresext.bin`), the song cache and Unity's `prefs`
  are in `~/.config/unity3d/srylain Inc_/Clone Hero/`. Profiles and
  settings are in `~/.clonehero/`.
- **`prefs` holds three kinds of data:**
  - the guitar bindings and calibration (Rewired's keys)
  - the window settings
  - a Unity login token

  Never sync the whole file.
- **RomM keeps saves only for entries in its library.** Clone Hero's
  saves live under an entry added by hand, which the agent finds by name
  (`famidrive.romm.apps`).

## Kodi

- **Kodi never sets `_NET_WM_PID`.** gamescope-fg finds its window's
  process through the X server (XRes, `xrestop`).
- **The joystick add-on has no maps for xpad or xpadneo pads** under
  their own names. FamiDrive seeds maps (the Xbox 360 pad's layout).
- **HDR works under gamescope.**

## Other emulators

- **RPCS3 installs firmware only through its window,** which waits for a
  click before and after (#48). Never run `--installfw` unattended.
- **RetroArch sorts saves into a folder per core by default**
  (`sort_savefiles_enable`). FamiDrive turns that off so `<game>.srm`
  sits in `saves/`, where the agent looks.
- **RetroArch names a save after the path it was given.** ES-DE hands
  over a link for folder games, and a `.cue` looks for its `.bin` beside
  that path, so RetroArch gets the real path (`readlink -f`).
- **SwanStation looks for its BIOS by one name per region**
  (`scph5501.bin` US, `scph5502.bin` Europe, `scph5500.bin` Japan).
  FamiDrive links whatever the library has under those names.
- **A dangling link in RetroArch's system folder** (`Mupen64plus`
  pointing into the library after a firmware pull removed it) stopped
  the N64 core writing its game database, so Mario Party 3 got the wrong
  save type and wouldn't start. Stale firmware links are removed at
  session start.

## Heroic, JellyCon

- **Heroic's installed games** are in `gog_store/installed.json`,
  `legendaryConfig/legendary/installed.json` and
  `nile_config/nile/installed.json` under `~/.config/heroic`; titles are
  in `store_cache/<store>_library.json`. `heroic --no-gui
  "heroic://launch?appName=…&runner=…"` exits when the game does.
- **An Epic update that fails right away** in Heroic: look in
  `~/.local/state/Heroic/logs/games/<app>_legendary/update.log`, which
  has legendary's traceback. Heroic shows nothing. Found on the first
  console 2026-12-06: Fortnite's 44.00 patch hit legendary's 2048 MiB
  `MemoryError`, now raised by `max_memory` (emulators.nix). legendary's
  `--dry-run` doesn't stop `legendary update`, which downloads for real.
- **JellyCon's server** is `server_address` in its settings.xml.
  Add-ons from outside Kodi's repository ask to be enabled once on
  Kodi's first start.

## Lutris

- **Lutris itself is a `buildFHSEnv` package** (its own bubblewrap
  sandbox, `lutris-<version>-fhsenv`), and so is nixpkgs'
  `umu-launcher` (`umu-launcher-<version>-bwrap`, a separate, nested
  sandbox). Found on the first console 2026-10-14, installing Battle.net
  through Lutris: `custom_wine_path` pointed at `umu-launcher`'s own
  `bin/umu-run`, whose shebang is nixpkgs-unstable's bash (pinned for
  umu-launcher/Heroic/GE-Proton in flake.nix's overlay). That bash
  aborted with a stack-smashing failure during its own dynamic-linker
  startup (SIGABRT, lutris.log's exit 134) every time, nested inside
  Lutris's sandbox - 100% reproducible through a real install, 0%
  reproducible replaying the exact same env vars outside any sandbox.
  The release's own bash (also present throughout the same nested
  sandbox, used by everything else there) never crashed. The fix
  (`stores.nix`'s `umuRun`) runs the very same `umu-run` script, byte
  for byte, under the release's bash instead - `bash umu-run args`
  ignores whatever shebang the script already has - with nothing else
  about it changed.
- **`is_umu_path()` (Lutris's wine runner) matches `custom_wine_path` by
  filename alone** (`umu-run`), not by store path, so a FamiDrive-built
  wrapper has to keep that exact name to still be treated as umu.
- **A failed install's output is gone once its window closes.** Lutris
  0.5.22 keeps a command's output only in the install window (or with
  `lutris -d`), not in `~/.cache/lutris/lutris.log`. Found on the first
  console 2026-10-15: New Vegas's GOG setup quit with "Command exited with
  code 256" within 3 seconds of Lutris making its prefix, with no Inno
  Setup log in the prefix's Temp (so before the setup itself ran). Run
  by hand, with the same Proton, in and out of Lutris's sandbox, the
  setup started every time. Installing again from Lutris, with the
  prefix already made, worked. Photograph the window before closing it.
- **Testing a Proton prefix by hand:** umu's container has its own
  `/tmp`, so a test prefix there never shows up outside it. Use a folder
  in the home directory, and `xvfb-run` to keep windows off the TV.

## New Vegas

- **Bethesda's launcher overwrites `My Games/FalloutNV/Fallout.ini`**
  with the game's `Fallout_default.ini` (read-only) when it finds no
  `FalloutPrefs.ini`, which throws away a mod list's settings. Found on
  the first console 2026-10-15, running it to see what it records for the
  graphics card. Set `Fallout.ini` aside first, or rebuild it with
  `nv_inis` (famidrive-nexusmods) afterwards.
- **A game that keeps restarting is starting its launcher**, which is
  the patched game once FamiDrive swaps it in. New Vegas does that when
  `FalloutPrefs.ini` doesn't match the card: the identifier
  (`uVideoDeviceIdentifierPart1`–`4`, all zeros through DXVK) and the
  name (`sD3DDevice`, Vulkan's device name). `nvse.log`'s time changes
  with every start.

## The console

- **A full system disk:** Steam's download queue filled the first console's
  root disk twice (#90). Watch `df` before blaming anything else: a full
  disk showed up as an empty save (which went to RomM, now refused,
  #85), a black Heroic window and a paused Steam queue.
- **`pgrep -f` from SSH matches its own command line** when the pattern
  is in it. Killing by such a pattern killed the SSH session. Use
  `ps -C <name>` or a PID you've checked.
- **Two agent runs at once:** reconcile, save-pull and save-push take a
  lock per player. Don't run two by hand in parallel to test.

## NixOS releases

What broke moving from 26.05 to 26.11 (2026-12), so the next move
knows where to look:
- **Scripted initrd removed.** `boot.initrd.systemd.enable` and
  `boot.initrd.verbose` are assertion failures now, not no-ops.
- **greetd's PAM auth is one `substack` of `login`.** The `unix` rule
  isn't in greetd's own rules anymore, so a rule ordered against
  `rules.auth.unix` fails to evaluate. The picker's no-password rule
  goes before `rules.auth.login` instead.
- **GStreamer 1.28 dropped gst-vaapi.** The `va` plugin
  (gst-plugins-bad) is the only VA-API encoder.
- **xdg-desktop-portal 1.22 needs `graphical-session.target`**
  (`Requisite=`). The TV session never reached it, so the portal failed
  on every start, and a switch that tried to restart it exited 4. The
  session now starts `famidrive-session.target`, which binds it.
- **The kernel has lockdown and module signing on**
  (`SECURITY_LOCKDOWN_LSM`, `MODULE_SIG`). 26.05's had neither, so
  Fortnite's anti-cheat (`lockdown=integrity`) couldn't run on it.
  See [Anti-cheat](#anti-cheat) for what it took after that.

## Anti-cheat

- **Epic's anti-cheat checks who signed the boot, not just that it was
  signed.** It reads the TPM's event log for the certificates the
  firmware used, and keys sbctl made on the console aren't ones Epic trusts.
  So `famidrive.antiCheat` boots CachyOS's signed kernel and
  systemd-boot (from github:xddxdd/nix-cachyos-kernel's `eac/`), and
  nixpkgs' own kernel with its modules' certificates added (the first
  try, 2026-12-04) is gone.
- **Under lockdown, an unsigned module stops the boot.** With nixpkgs'
  kernel and no certificates in the image, every module was refused and
  the first console stopped at "Load Kernel Modules" (2026-12-04). CachyOS's
  kernel only loads what CachyOS signed, so an out-of-tree module
  (xpadneo, xone) fails the build's assertion instead.
- **Limine takes the kernel from the bootspec (boot.json),** not from
  `$out/kernel`. Swapping only `$out/kernel` still booted the old image.
- **EAC's checks are listed in the game itself:** the Linux messages in
  `EasyAntiCheat/Localization/en_us.cfg`. Each missing one is an "Action
  Required" window in front of the game, one at a time.

## Nix and CI

- **writeShellApplication runs shellcheck.** A variable that's only used
  when an option is on breaks the build when it's off. Wrap it in
  `optionalString`.
- **The Python tools' packages run flake8** (`writePython3Bin`), and their
  unit tests don't. A lambda assigned to a name (E731) passed every test
  and still failed CI. Build `.#checks.<system>.pkg-<name>` as well as the
  tool's test before pushing.
- **Name clashes in checks:** a flake check can't share a name with a
  package, so packages are checked as `pkg-<name>`.
- **Defining one attribute twice:** set `systemd.services` and similar
  attributes once per module, or combine the pieces with `lib.mkMerge`.
  `//` is shallow: `{ services.a = …; } // { services.b = …; }` drops `a`.
- **Example consoles are only evaluated,** so shell that fails ShellCheck
  only at build time used to pass CI. `console-family-launch` runs ShellCheck
  over every system's hooks and command. A `case` on a constant word is
  SC2194.
- **USAGE.md is generated:** regenerate it after any option change, and
  after rebasing a PR over another that changed options (merges can
  leave it stale). Write the build output to a temp file and check it's
  non-empty before copying, or a failed build empties USAGE.md.
- **The site can build from stale docs.** Astro caches the content
  collection, so after a change to a remark or rehype plugin the pages
  can keep the old output. `rm -rf .astro node_modules/.astro dist` in
  `site/` before building. Found 2026-12-10, when a plugin fix still
  failed `bun run test` until the cache went.
- **A doc's image path is relative until Astro builds it,** so a rehype
  plugin that copies an `<img>`'s `src` into a link gets
  `images/x.svg`, which the site's link check rejects. Fill the link in
  from the built image in the page's script
  (`rehype-figures.ts`, `[...slug].astro`).
- **Testing a branch on the console** without merging:
  `nixos-rebuild switch --flake /etc/nixos#<host> --override-input
  famidrive github:<owner>/FamiDrive/<branch>`.
