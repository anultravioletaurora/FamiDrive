# Installation

A FamiDrive console is a private flake with two files of its own,
`flake.nix` and `configuration.nix`, plus the
`hardware-configuration.nix` NixOS made. It usually lives in
`/etc/nixos`. There are two ways to get there:

- [Fresh NixOS install](#fresh-nixos-install): a PC with no operating
  system yet, or one running something FamiDrive will replace
- [Existing NixOS install](#existing-nixos-install): a NixOS console you
  already have, moved over to FamiDrive

Both use the same [Secrets](#secrets) and
[RomM entries to add by hand](#romm-entries-to-add-by-hand), and
[Secure Boot](#secure-boot), [Fortnite](#fortnite) and [Updating](#updating) work the same way
after. Every option, with what
it does and its default, is in [USAGE.md](USAGE.md).

`lib.mkConsole` builds on FamiDrive's own pinned nixpkgs, so every console built
from the same FamiDrive revision runs the same emulator builds, which
netplay needs.

## Fresh NixOS install

For a PC with no operating system yet, or one running something else
(Windows, SteamOS, another Linux) that FamiDrive will replace. Installing
**erases the disk you install to**, so copy off anything you want to keep
first. Keeping another system beside FamiDrive (dual boot) works with
NixOS, but isn't covered here.

**You'll need:**
- a 64-bit PC (x86_64) with an AMD or Intel graphics card. Nvidia should
  work, but it's untested ([#77](https://github.com/anultravioletaurora/FamiDrive/issues/77)).
- a USB stick of 4 GB or more
- a keyboard for the install (only for the install: the console is played
  with controllers after)
- an internet connection, wired if you can
- optionally, a second disk for the game library, and another computer to
  SSH in from, which makes editing the config much easier

1. **Download NixOS 26.11:** the graphical installer ISO from
   [nixos.org/download](https://nixos.org/download/#nixos-iso). Write it
   to the USB stick with [Fedora Media Writer](https://flathub.org/apps/org.fedoraproject.MediaWriter)
   or [balenaEtcher](https://etcher.balena.io), or from a terminal on
   Linux or macOS with `dd`, where `/dev/sdX` is the USB stick (this
   erases it):

   ```sh
   sudo dd if=nixos-graphical-*-x86_64-linux.iso of=/dev/sdX bs=4M status=progress conv=fsync
   ```
2. **Set up the PC's firmware** (its BIOS or UEFI settings, usually Del
   or F2 at power-on). Boot in **UEFI mode**, and turn **Secure Boot off**:
   the NixOS installer isn't signed for it ([Secure Boot](#secure-boot)
   turns it back on after). Then boot from the USB stick
   (often F12 or F8 for a boot menu).
3. **Install NixOS.** The installer opens on its own. Choices that matter
   for FamiDrive:
   - **Location and language:** your real ones. FamiDrive's time zone,
     and later its language ([#100](https://github.com/anultravioletaurora/FamiDrive/issues/100)),
     come from them.
   - **Desktop:** **No desktop.** FamiDrive brings its own TV session.
   - **Unfree software:** allow it. Steam and some drivers need it.
   - **Users:** create the first player's account, with the name you'll
     use for them in FamiDrive (`alice` below), and a password. The TV
     never asks for it, but SSH and `sudo` do.
   - **Computer name:** what the console is called on your network, and the
     name its config is built under (`tv` below).
   - **Partitions:** erase the disk. Leave encryption off: a console that asks
     for a password at every boot has no keyboard to type it on.

   Reboot when it's done, and take the USB stick out.
4. **Log in** on the text console as the account you made. On Wi-Fi,
   connect (the installer turns on NetworkManager):

   ```sh
   nmcli device wifi connect "<network>" password "<password>"
   ```

   To SSH in from another computer, find the console's address:

   ```sh
   ip a
   ```
5. **Make `/etc/nixos` a FamiDrive console.** The installer left
   `configuration.nix` and `hardware-configuration.nix` there. Add a
   `flake.nix` beside them, with `nixosConfigurations.tv` named after the
   computer name:

   ```nix
   # flake.nix
   {
     inputs.famidrive.url = "github:anultravioletaurora/FamiDrive";

     outputs = { famidrive, ... }: {
       nixosConfigurations.tv = famidrive.lib.mkConsole ./configuration.nix;
     };
   }
   ```

   In `configuration.nix`, keep everything the installer wrote,
   especially `system.stateVersion`, the boot loader, networking, time
   zone and the user account, and add a `famidrive` block:

   ```nix
   famidrive = {
     enable = true;
     players.alice = { };          # the account the installer made
     lanes = [ "roms" "steam" ];
     romm.enable = false;          # or true, with the steps below
     localRoms.gc = "/srv/roms/gamecube";   # games already on the console, by system
   };
   ```

   Every option is in [USAGE.md](USAGE.md), and
   [Players](../README.md#players) covers more than one player and the
   guest.
   - **Without a RomM server:** keep `romm.enable = false`. No secrets
     are needed. Games come from folders on the console (`localRoms`);
     plugging in a drive and having it just work is
     [#99](https://github.com/anultravioletaurora/FamiDrive/issues/99).
   - **With RomM:** set `romm.enable = true` and `endpoints.romm`, and
     give the console its age key and each player's token. Make the key:

     ```sh
     sudo mkdir -p /var/lib/sops-nix
     sudo nix --extra-experimental-features 'nix-command flakes' shell nixpkgs#age -c age-keygen -o /var/lib/sops-nix/key.txt
     ```

     The command prints the console's public key (`age1…`). Put it in
     `/etc/nixos/.sops.yaml` (with yours, if you'll edit secrets from
     another computer):

     ```yaml
     creation_rules:
       - path_regex: secrets\.yaml$
         age: age1…
     ```

     Then open `secrets.yaml` with sops, which finds `.sops.yaml` from
     the folder you're in:

     ```sh
     cd /etc/nixos && sudo env SOPS_AGE_KEY_FILE=/var/lib/sops-nix/key.txt nix --extra-experimental-features 'nix-command flakes' run nixpkgs#sops -- secrets.yaml
     ```

     and add alice's token, as in [Secrets](#secrets):

     ```yaml
     alice:
       romm: rmm_…
     ```

     Last, point `configuration.nix` at it:

     ```nix
     sops.defaultSopsFile = ./secrets.yaml;
     sops.age.keyFile = "/var/lib/sops-nix/key.txt";
     ```
   - **A second disk for the library:** format it, where `/dev/<disk>` is
     that disk (this erases it):

     ```sh
     sudo mkfs.ext4 -L famidrive /dev/<disk>
     ```

     and mount it at `/var/lib/famidrive` in `configuration.nix`:

     ```nix
     fileSystems."/var/lib/famidrive" = {
       device = "/dev/disk/by-label/famidrive";
       options = [ "nofail" ];
     };
     ```
6. **Build and switch.** If `/etc/nixos` is a git repository, add new
   files first, because flakes only see what git tracks:

   ```sh
   cd /etc/nixos && sudo git add -A
   ```

   Then build:

   ```sh
   sudo nixos-rebuild switch --flake /etc/nixos#tv --extra-experimental-features 'nix-command flakes'
   ```

   The first build downloads several gigabytes (Steam, the emulators,
   ES-DE). FamiDrive turns flakes on, so later rebuilds don't need the
   last flag.
7. **Reboot.** After the boot screen, the TV shows ES-DE, or "Who's
   playing?" with more than one player.

   ```sh
   sudo reboot
   ```
8. **First run, on the TV:**
   - **Controllers:** 2.4 GHz dongles and wired pads work as they are.
     For a Bluetooth pad, put it in pairing mode and launch Controllers
     → Pair a Controller (always the first entry): the first pad found
     is paired, and toasts say how it went. Controllers → Forget
     <controller> unpairs one.
     [CONTROLLERS.md](CONTROLLERS.md) has each pad's notes.
   - **Wi-Fi:** Settings lists the networks in range as "Wi-Fi:
     <network>". An open one joins when launched. For one with a
     password, press Select on it, choose "Edit this game's metadata",
     type the password as its **Sort name** with ES-DE's on-screen
     keyboard, Save, then launch it. The password is wiped from ES-DE's
     list after joining, and the console remembers the network.
     Settings → Ethernet shows the wired port: cable, address, speed and
     hardware address. The lists are as they were when ES-DE started.
   - **Steam:** sign in under Steam → Steam Settings, the first entry
     in the Steam system.
   - **The other PC stores**, if `lanes` has `"stores"`: Epic under
     Epic Games Store → Heroic Games Launcher; GOG, Amazon, Battle.net,
     EA, Ubisoft and Humble Bundle under Lutris → Lutris. Each launcher
     is the first entry in its system, after any favorites
     (`famidrive.stores` says which launcher has each).
     For Battle.net, launch Lutris → Install Battle.net, and close
     Battle.net's sign-in window when the installer gets there; sign
     in the first time you start Battle.net. Then install games from
     Battle.net itself: each one it installs is in the Lutris system
     the next time ES-DE starts.
   - **Jellyfin:** sign in once in Media.
   - **RomM:** with a token, the library pull starts by itself (every
     30 minutes). To start it now, over SSH:

     ```sh
     sudo systemctl start romm-library-pull
     ```

     Then add the [RomM entries](#romm-entries-to-add-by-hand) for the
     apps you turned on.

## Existing NixOS install

This is the path the first console takes: an existing NixOS gaming PC whose
ROM drive is wiped and refilled from RomM, with old saves imported into
RomM along the way.

1. **Back up saves** off the console: Dolphin's `GC/` and `Wii/`, Eden's
   `nand/user/save`, Prism's instances, Steam's `userdata`, and
   `/etc/nixos`. For `/etc/nixos`, for example:

   ```sh
   sudo tar czf ~/etc-nixos-backup.tar.gz /etc/nixos
   ```

   Then note the current generation number; it's the way back:

   ```sh
   nixos-rebuild list-generations
   ```
2. **Write the host files.** Add a `flake.nix` to `/etc/nixos`, with
   `nixosConfigurations.tv` named after the console:

   ```nix
   # flake.nix
   {
     inputs.famidrive.url = "github:anultravioletaurora/FamiDrive";

     outputs = { famidrive, ... }: {
       nixosConfigurations.tv = famidrive.lib.mkConsole ./configuration.nix;
     };
   }
   ```

   Then add FamiDrive to `configuration.nix`. A whole one looks like
   this:

   ```nix
   # configuration.nix
   {
     imports = [ ./hardware-configuration.nix ];

     networking.hostName = "tv";
     boot.loader.systemd-boot.enable = true;
     system.stateVersion = "26.11";

     famidrive = {
       enable = true;
       players.alice = { };                   # a Linux account and RomM user, both "alice"
       lanes = [ "roms" "steam" ];
       endpoints.romm = "https://romm.example.org";
       endpoints.jellyfin = "https://jellyfin.example.org";
       media.jellyfin.enable = true;
       controllers.gamecube.ports = [ "gamepad" ];
     };

     sops.defaultSopsFile = ./secrets.yaml;   # the RomM token, step 3
     sops.age.keyFile = "/var/lib/sops-nix/key.txt";
   }
   ```

   Keep `system.stateVersion` at the original install's value. Make the
   existing account a player (`famidrive.players.<account> = { };`), so
   the Steam library and emulator data carry over. Carry over anything
   else the old config did that isn't about Steam (Sunshine, Avahi,
   Bluetooth, GPU tools). Fill in `endpoints.romm`, and set `owner` on
   the player if their RomM username isn't the account's name (see
   [Players](../README.md#players)). Every option is in
   [USAGE.md](USAGE.md).
3. **Give the console its RomM token.** Make an age key on the console:

   ```sh
   sudo mkdir -p /var/lib/sops-nix
   sudo nix --extra-experimental-features 'nix-command flakes' shell nixpkgs#age -c age-keygen -o /var/lib/sops-nix/key.txt
   ```

   Add the public key it prints (`age1…`) to `/etc/nixos/.sops.yaml`:

   ```yaml
   creation_rules:
     - path_regex: secrets\.yaml$
       age: age1…
   ```

   Create a Client API Token in RomM with the scopes under
   [Secrets](#secrets), and put it in the host's `secrets.yaml` with sops:

   ```sh
   cd /etc/nixos && sudo env SOPS_AGE_KEY_FILE=/var/lib/sops-nix/key.txt nix --extra-experimental-features 'nix-command flakes' run nixpkgs#sops -- secrets.yaml
   ```
4. **Prepare the library disk.** Wipe it and format it, where
   `/dev/<disk>` is that disk:

   ```sh
   sudo mkfs.ext4 -L famidrive /dev/<disk>
   ```

   The host mounts it by that label at `/var/lib/famidrive`:

   ```nix
   fileSystems."/var/lib/famidrive" = {
     device = "/dev/disk/by-label/famidrive";
     options = [ "nofail" ];
   };
   ```
5. **Build on the console itself.** If the host flake is a git repo, flakes
   only see files git tracks, so add them first:

   ```sh
   cd /etc/nixos && sudo git add -A
   ```

   Then build:

   ```sh
   nixos-rebuild build --flake /etc/nixos#tv --extra-experimental-features 'nix-command flakes'
   ```

   Nothing on the console changes yet. Fix things until it builds.
6. **Try it without committing,** over SSH:

   ```sh
   sudo nixos-rebuild test --flake /etc/nixos#tv
   ```

   That switches the running system but not the boot default, so if
   anything goes wrong, a reboot brings back the old system. The TV's
   session restarts by itself when the switch changed it
   ([`famidrive.session.restartOnSwitch`](USAGE.md#famidrivesessionrestartonswitch)).
   If a library folder is missing:

   ```sh
   sudo systemd-tmpfiles --create
   ```
7. **Pull a little first.** Set `romm.collection` to a small test
   collection:

   ```nix
   famidrive.romm.collection = "<test collection>";
   ```

   Switch to it with `nixos-rebuild test` as in step 6, then pull:

   ```sh
   sudo systemctl start romm-library-pull
   ```

   Check the games show up in ES-DE. Then set `romm.collection` back to
   `null` and let the full pull run (the timer does it every 30 minutes;
   it resumes where it stopped).
8. **Bring old saves in.** Copy them back into each emulator's save
   folder ([Bringing saves from another setup](../README.md#bringing-saves-from-another-setup)
   lists them). Sort out any duplicate Eden profiles first: FamiDrive
   syncs the one Eden runs games as; set the player's
   [`edenProfileId`](USAGE.md#famidriveplayersnameedenprofileid) only if
   that isn't the one with the real saves. Then reconcile as that
   player, here `alice`:

   ```sh
   sudo systemctl start romm-save-reconcile-alice
   ```

   Every save RomM doesn't have goes up, under their RomM user.
9. **Check:** a GameCube game, a Switch game and a Steam game each launch,
   take focus, and quit back to ES-DE; the controller works throughout; a
   new save shows up in RomM after quitting; Media → Jellyfin plays
   something. Add the [RomM entries](#romm-entries-to-add-by-hand) for
   the apps you turned on.
10. **Commit to it,** and reboot:

    ```sh
    sudo nixos-rebuild boot --flake /etc/nixos#tv
    sudo reboot
    ```

    Don't garbage-collect for a while: the old system's generation in the
    boot menu is the safety net.

## Secrets

Server addresses aren't secret and go in `configuration.nix`. Logins for
Jellyfin, Steam and the PC stores (in Heroic and Lutris) happen once in
each app, on the TV. The only secrets are in the host's `secrets.yaml`,
encrypted with [sops](https://github.com/getsops/sops) to the console's
[age](https://github.com/FiloSottile/age) key plus yours, and read on the
console by [sops-nix](https://github.com/Mic92/sops-nix). Each player's are
together under their name:

```yaml
alice:
  romm: rmm_…
  retroachievements: …
bob:
  romm: rmm_…
```

- `romm`: one per player, a RomM Client API Token (`rmm_…`)
  issued by that player's RomM user. The primary player's
  ([`famidrive.primaryPlayer`](USAGE.md#famidriveprimaryplayer)) also
  pulls the shared library. Scopes the agent uses: `roms.read`,
  `platforms.read`, `firmware.read`, `collections.read`,
  `collections.write` (the player's favorites, both ways with ES-DE's),
  `assets.read`, `assets.write`, `devices.read`, `devices.write`. A token
  made before 2026-10-19 may lack `collections.write`: favorites from
  RomM still come in, but stars added on the TV don't go up. Add `roms.write` to
  let a console write game IDs it worked out back to RomM (optional; skipped
  quietly without it).
- `retroachievements`: the player's RetroAchievements password, for
  players with `retroAchievements.username` set.
- `rpcn`: their RPCN account's password, for PS3 online
  (`famidrive.online.ps3.enable`, [PS3.md](Online-Play/PS3.md)).
- `nexusmods`: their Nexus Mods personal API key, for players with
  `nexusmods.games` set. Downloading needs a premium Nexus Mods account
  ([MODDING.md](MODDING.md)).
- `smb`: their password for file sharing, for players whose
  `smb.passwordFile` points at it ([File sharing](#file-sharing)).

Before 2026-10-10 these were top-level keys (`romm-token-alice`,
`retroachievements-alice`, `rpcn-password-alice`). Move each under its
player, with the new name, before rebuilding with a newer FamiDrive.

A console with `famidrive.romm.enable = false` needs no secrets and no sops
setup at all.

## File sharing

Each player's home folder is on the network over SMB, unless the console
sets `famidrive.smb.enable = false`. It's how to change the menu's music
(`ES-DE/music`, played from the player's next session on) or copy
recordings off (`Recordings`) from another computer. On a Mac the console
is under Network in Finder's sidebar, by its hostname; on Windows it's
under Network.

Sign in as the player's Linux account. Samba can't check a Linux
password, so each player needs an SMB password as well. Set it once on
the console:

```sh
sudo smbpasswd -a alice
```

Or keep it with the player's secrets, as `smb` under their name, and
point their `smb.passwordFile` at it; it's set at each boot:

```nix
sops.secrets."alice/smb" = { };
famidrive.players.alice.smb.passwordFile = config.sops.secrets."alice/smb".path;
```

The guest can't sign in.

## RomM entries to add by hand

RomM keeps saves only for games in its library, and some apps on the console
aren't ROMs. To sync their saves, add one entry for each in RomM's web
UI, once for the whole RomM server, with "Add Physical Game" (no file
needed) and exactly this name. Any platform works; the console doesn't
download physical entries, so an app's entry can sit with the console it
belongs to:

| Turned on with | RomM entry | What syncs |
|---|---|---|
| `cloneHero.enable` | `Clone Hero` (`cloneHero.romm.entry`) | each player's scores and profiles |
| `yarg.enable` | `YARG` (`yarg.romm.entry`) | each player's scores and profiles |
| `miis.wii.enable` | `Mii Channel` (`miis.wii.romm.entry`), on the Wii platform | each player's Wii Miis |

Without its entry, an app still works, and its saves stay on the console.

## Secure Boot

Fortnite's anti-cheat needs Secure Boot
([#258](https://github.com/anultravioletaurora/FamiDrive/issues/258)).
Nothing else in FamiDrive does, so it's off unless a host turns it on.
With it on, the boot menu is Limine instead of systemd-boot. It still
lists generations to roll back to. Limine is signed with keys that sbctl
makes on the console. Do this once FamiDrive already boots:

1. **Turn it on** in `configuration.nix`. The `boot.loader.systemd-boot`
   line can stay: FamiDrive turns it off.

   ```nix
   famidrive.boot.secureBoot.enable = true;
   ```
2. **Put the firmware in Setup Mode.** In the PC's firmware settings,
   under Secure Boot, clear or delete its keys. Different firmware calls
   this "Reset to Setup Mode", "Clear Secure Boot keys" or "Delete all
   keys". Leave Secure Boot off for now, and boot back into NixOS.
3. **Check there's room on the EFI partition** (`/boot`). Limine keeps
   its own copy of each kernel and initrd in its menu there, and
   systemd-boot's copies stay in `/boot/EFI/nixos` until you remove them.
   With AMD's or Intel's graphics loaded early (the default), one
   kernel and initrd come to about 90 MB, so a 512 MB partition fills
   up fast. Compare `df -h /boot` with `du -sh /boot/EFI/nixos`. If
   there isn't room for Limine's copy as well, keep fewer generations
   for this first rebuild with `boot.loader.limine.maxGenerations = 2;`.
   Once Limine boots, remove `/boot/EFI/nixos`, then remove the
   `maxGenerations` line.

   Found on the first console 2026-12-03: 250 MB free on a 511 MB partition,
   with three kernels taking 262 MB.
4. **Rebuild.** It makes the keys in `/var/lib/sbctl`, enrolls them
   alongside Microsoft's and the firmware's own (graphics cards and other
   operating systems still need those), and signs Limine:

   ```sh
   sudo nixos-rebuild boot --flake /etc/nixos#tv
   sudo sbctl status
   ```

   `sbctl status` should list Microsoft under vendor keys. Some
   firmware only leaves Setup Mode at the next reboot, so reboot (with
   Secure Boot still off) and run `sudo sbctl status` again: Setup Mode
   should now say disabled. If it still says enabled, enrolling failed
   (the firmware wasn't in Setup Mode during the rebuild). Fix that,
   then enroll by hand: `sudo sbctl enroll-keys -m -f`.

   Found on the first console 2026-12-03 (AMI firmware): Setup Mode still
   read enabled right after enrolling, and disabled after a reboot.
5. **Turn Secure Boot on** in the firmware, and boot. Don't let the
   firmware put its factory keys back while you do: say no to anything
   that offers to install default or factory keys. On ASUS boards,
   Secure Boot is turned on by setting **OS Type** to "Windows UEFI
   mode" ("Other OS" means off); despite the name, it enforces whatever
   keys are enrolled, yours included.

   Found on the first console 2026-12-03 (ASUS): after switching OS Type,
   the firmware had its factory keys back in place of the ones sbctl
   enrolled, and refused Limine with a "Secure Boot Violation". If that
   happens, set OS Type back to "Other OS", clear the keys again (step
   2), boot, run `sudo sbctl enroll-keys -m -f`, and turn Secure Boot
   on again. `sudo sbctl list-enrolled-keys` should show your own keys
   (owned by the GUID in `sbctl status`) before you do.

   Check it:

   ```sh
   bootctl status | grep 'Secure Boot'
   ```

   It should say `enabled (user)`. Pick an older generation in the boot
   menu once, to make sure rolling back still boots.

The keys stay on the console: don't copy `/var/lib/sbctl` off it. A fresh
install makes new keys, so repeat these steps after one.

To turn it off later, turn Secure Boot off in the firmware first, then
set `famidrive.boot.secureBoot.enable = false` and rebuild.

Fortnite needs more than this: Epic's anti-cheat doesn't accept keys
made on the console. See [Fortnite](#fortnite).
[#258](https://github.com/anultravioletaurora/FamiDrive/issues/258) has
what's known so far.

## Fortnite

Fortnite's anti-cheat (Easy Anti-Cheat v2) checks the console before the
game starts. It wants Secure Boot, kernel lockdown, kexec loading off and
the IOMMU on, and it runs a service of its own on the console. Each thing it
finds missing is an "Action Required" window in front of the game.

Secure Boot with the console's own keys isn't enough: EAC only accepts a
boot signed with keys Epic trusts. So with `famidrive.antiCheat` on, the
console boots [CachyOS](https://cachyos.org/blog/2611-november-release/)'s
EAC kernel through CachyOS's signed systemd-boot, both as CachyOS ships
them, and CachyOS's CA goes into the firmware's Secure Boot db, beside
the console's own keys and Microsoft's. systemd-boot replaces Limine as the
boot menu, and still lists generations to roll back to. That kernel only
loads drivers CachyOS signed, so xpadneo is off (Xbox pads over
Bluetooth use the kernel's own driver) and the Xbox Wireless Adapter
can't be used.

Set up [Secure Boot](#secure-boot) first, and install Fortnite in Heroic
(the Epic system). Then:

1. **Check there's room on the EFI partition** (`df -h /boot`). The EAC
   kernel is about 15 MB, and each generation adds an initrd of up to
   80 MB with graphics loaded early. Limine's files stay on the
   partition for now, as a way back. If it's tight, set
   `boot.loader.systemd-boot.configurationLimit = 2;` for this first
   rebuild.
2. **Turn it on** next to Secure Boot, and rebuild with `boot`, not
   `switch`. `--install-bootloader` puts systemd-boot on the EFI
   partition, which Limine had until now:

   ```nix
   famidrive.boot.secureBoot.enable = true;
   famidrive.antiCheat.enable = true;
   ```

   ```sh
   sudo nixos-rebuild boot --install-bootloader --flake /etc/nixos#tv
   ```

   The rebuild also adds CachyOS's CA to the Secure Boot db, signed with
   the console's own keys. Check that it's there before rebooting:

   ```sh
   sudo sbctl list-enrolled-keys | grep -i cachyos
   ```

   If it isn't, the rebuild said why. Fix that, then run
   `sudo /nix/var/nix/profiles/system/sw/bin/famidrive-anticheat-enroll`.
   Changing the db changes what the TPM measures, so a disk unlocked by
   the TPM (LUKS, BitLocker on another drive) asks for its passphrase or
   recovery key once.
3. **Reboot.** The firmware should start systemd-boot ("Linux Boot
   Manager"). If it starts Limine, pick Linux Boot Manager in the
   firmware's boot menu, or put it first with `efibootmgr`. Check it:

   ```sh
   uname -r                             # ...-cachyos-eac
   cat /sys/kernel/security/lockdown   # [integrity]
   bootctl status | grep 'Secure Boot'  # enabled (user)
   ```

   If the firmware refuses systemd-boot with a "Secure Boot Violation",
   CachyOS's CA didn't make it into the db: boot Limine from the
   firmware's boot menu (its generations are still there), and go back
   to step 2. Once the EAC kernel boots, `/boot/limine` can go.
4. **Install EAC's service, once.** Its installer needs root, and asks
   for a password the TV can't give, so you answer it over SSH. Run this,
   then launch Fortnite on the TV and answer **Yes** when Easy Anti-Cheat
   asks to install:

   ```sh
   sudo famidrive-anticheat-install
   ```

   The game downloads EAC's installer each launch; this waits for it,
   runs it as root, and allows every player (and the guest) to use the
   service. When FamiDrive adds a player later, run it again: with the
   service already installed it only adds the new players.
5. **Launch Fortnite again.**

Turning `antiCheat` on also turns on Flatpak (EAC's installer uses it to
get out of the game's container), nix-ld, and blocks hibernation
(lockdown does). To turn it off, set `famidrive.antiCheat.enable =
false` and rebuild with `--install-bootloader` again: Limine comes back.
CachyOS's CA can stay in the db.

## Updating

Updating later is the same for every console:

```sh
cd /etc/nixos && sudo nix flake update famidrive && sudo nixos-rebuild switch --flake /etc/nixos#tv
```

If an update misbehaves, pick the previous generation in the boot menu.

### A new NixOS release

FamiDrive moves to each new NixOS release a few days after it comes
out, twice a year. The console moves with it on the next update; there's
nothing to download. Keep `system.stateVersion` as it is: it records the
release the console was first installed with, not the one it runs.

Your own config might set options that the new release renamed or
removed. A renamed option only prints a warning during the rebuild, and
still works. A removed one stops the rebuild with a message saying what
to do. Either way, fix the option in your config, and the TV keeps
running the old generation until a rebuild succeeds.

Moving to 26.11 (2026-12):
- `boot.initrd.systemd.enable` and `boot.initrd.verbose` are gone: the
  initrd is always systemd's now. Remove them.
- `services.avahi.publish.*` moved to `services.avahi.settings.publish.*`.
  For example, `publish.enable = true` is now
  `settings.publish.disable-publishing = false`. The rebuild's warning
  gives the new name for each one.
