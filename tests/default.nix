# What `nix flake check` runs, on every pull request (.github/workflows).
#
#   - unit tests for FamiDrive's own Python tools, with no server, Steam
#     or TV: each one against made-up files in a temp folder
#   - example consoles, evaluated (not built: a whole console is many GB), with
#     checks on what the module made of them
#   - every package in the flake, built
#
# What needs real hardware or a real RomM (the session on a TV, games,
# controllers, save sync against a server) is tested on a console after merging.
{ self, nixpkgs, pkgs, system }:

let
  inherit (nixpkgs) lib;

  unit = name: script: python: pkgs.runCommand "test-${name}" { nativeBuildInputs = [ python ]; } ''
    export HOME=$TMPDIR
    python3 ${./. + "/${name}_test.py"} ${script}
    touch $out
  '';

  # A console from a host module, the way lib.mkConsole builds one, plus what
  # every NixOS host needs that a test has no real value for.
  console = host: lib.nixosSystem {
    inherit system;
    modules = [
      self.nixosModules.default
      {
        networking.hostName = "test";
        fileSystems."/" = { device = "/dev/disk/by-label/nixos"; fsType = "ext4"; };
        boot.loader.systemd-boot.enable = true;
        system.stateVersion = "26.05";
        # The secrets file only matters when the console is built and run.
        sops.defaultSopsFile = "/nonexistent/secrets.yaml";
        sops.validateSopsFiles = false;
      }
      host
    ];
  };

  # Evaluates the whole console (every module, option and assertion) without
  # building it, then checks what came out. A failing check names itself.
  expect = name: host: checks:
    let
      c = (console host).config;
      failed = lib.filter (x: !x.ok) (checks c);
    in
    pkgs.runCommand "console-${name}" { } (
      if failed != [ ] then
        throw "console ${name}: ${lib.concatMapStringsSep "; " (x: x.what) failed}"
      else ''
        echo ${builtins.unsafeDiscardStringContext c.system.build.toplevel.drvPath} > $out
      '');
  check = what: ok: { inherit what ok; };
  etcJson = c: name: builtins.fromJSON c.environment.etc.${name}.text;

  # USAGE.md, from every option a console can set (not internal or hidden
  # ones). A value that can't be shown without a real console (a default
  # computed from another option) comes out as null.
  usageDoc =
    let
      safe = v: let r = builtins.tryEval (builtins.deepSeq v v); in if r.success then r.value else null;
      all = lib.optionAttrSetToDocList (console { }).options;
      hidden = map (o: o.name) (lib.filter (o: o.visible == false || o.internal) all);
      options = lib.filter (o: lib.hasPrefix "famidrive." o.name && !lib.hasInfix "._module." o.name
          && !lib.any (h: o.name == h || lib.hasPrefix "${h}." o.name) hidden)
        all;
      json = builtins.unsafeDiscardStringContext (builtins.toJSON (map (o: {
        inherit (o) name type readOnly;
        description = safe (o.description or null);
        hasDefault = o ? default;
        default = safe (o.default or null);
        example = safe (o.example or null);
      }) options));
    in
    pkgs.runCommand "USAGE.md" { nativeBuildInputs = [ pkgs.python3 ]; } ''
      python3 ${./usage_doc.py} ${builtins.toFile "famidrive-options.json" json} > $out
    '';
  # A family: two players with RomM, a guest, every lane.
  familyHost = {
    networking.networkmanager.enable = true;   # as NixOS's installer sets it up
    famidrive = {
      enable = true;
      lanes = [ "roms" "steam" "stores" "minecraft" ];
      steam.offlineGames = [ "570" ];        # Dota 2, as if Steam's labels were wrong
      steam.onlineGames = [ "1091500" "1172380" ];
      players = {
        alice.romm.tokenFile = "/run/secrets/alice-token";
        alice.thunderstore.games = {
          "892970".mods."ValheimModding-Jotunn-2.30.2" = "sha256-iq6S2ivg62ggzUz1fi9sHWrQ1zjUkVlm58PXqU6amw8=";
          "632360" = { };   # Risk of Rain 2: BepInEx alone
        };
        bob.owner = "bobby";
        bob.smb.passwordFile = "/run/secrets/bob-smb";
      };
      primaryPlayer = "alice";
      guest.enable = true;
      switch.ryujinx.games = [ "01006A800016E000" ];
      endpoints.romm = "https://romm.example.org";
      endpoints.jellyfin = "https://jellyfin.example.org";
      media.jellyfin.enable = true;
      media.kodi = {
        enable = true;
        sources.Movies = { path = "/media/movies"; content = "movies"; };
        addons = p: [ p.a4ksubtitles ];
      };
      minecraft.instances."Test Server" = {
        minecraft = "26.2";
        players = [ "alice" ];
        servers = [ { name = "Test"; address = "mc.example.org"; } ];
      };
      yarg.enable = true;
      osu.enable = true;
      superTuxKart.enable = true;
      superTux.enable = true;
      superTuxParty.enable = true;
      superTuxAdvance.enable = true;
      extremeTuxRacer.enable = true;
      tuxPaint.enable = true;
      spaceCadetPinball.enable = true;
      miis.wii.enable = true;
      controllers.wii.remotes = [ "real" "emulated" ];
      cloneHero = {
        enable = true;
        songs."AFI - Miss Murder" = "05185565cb931978c11de73d3048206e";
        audioOffset = 200;
      };
    };
    nix.gc.options = "--delete-older-than 30d";   # a host's own choice wins
  };
in
{
  # Every system's launch shell on the family console, through ShellCheck as
  # famidrive-launch's build does (writeShellApplication), without
  # building the console's emulators. Found 2026-10-07: a Ryujinx hook that
  # evaluated fine failed the first console's build.
  console-family-launch =
    let
      systems = (console familyHost).config.famidrive.systems;
      script = builtins.unsafeDiscardStringContext (''
        #!/usr/bin/env bash
        set -euo pipefail
        ROM="$1"; system="$2"; sync=""
        case "$ROM" in
      '' + lib.concatStrings (lib.mapAttrsToList (name: s: ''
          ${name})
            ${s.before}
            bash -c ${lib.escapeShellArg s.command}
            ${s.after}
            ;;
      '') systems) + ''
        esac
      '');
    in
    pkgs.runCommand "test-console-family-launch" { nativeBuildInputs = [ pkgs.shellcheck ]; } ''
      shellcheck -e SC2016 ${builtins.toFile "famidrive-launch.sh" script}
      ${lib.concatStrings (lib.mapAttrsToList (name: s: ''
        shellcheck -s bash -e SC2016 ${builtins.toFile "command-${name}.sh" (builtins.unsafeDiscardStringContext s.command)}
      '') systems)}
      touch $out
    '';

  # USAGE.md is generated: this fails when it's out of date.
  usage-doc = pkgs.runCommand "test-usage-doc" { passthru.doc = usageDoc; } ''
    if ! diff -u ${../docs/USAGE.md} ${usageDoc}; then
      echo "USAGE.md is out of date. Regenerate it:" >&2
      echo "  nix build .#checks.x86_64-linux.usage-doc.doc && cp result docs/USAGE.md" >&2
      exit 1
    fi
    touch $out
  '';

  # Static types for every Python tool, strict (mypy.ini), with each
  # library the tools import, so what comes from one is checked too.
  types =
    let
      src = lib.fileset.toSource {
        root = ../.;
        fileset = lib.fileset.unions [
          ../mypy.ini
          (lib.fileset.fileFilter (f: f.hasExt "py") ../pkgs)
          (lib.fileset.fileFilter (f: f.hasExt "py") ../scripts)
        ];
      };
      python = pkgs.python3.withPackages (ps: [
        ps.mypy ps.types-requests ps.types-pyyaml
        ps.requests ps.cryptography ps.pyyaml ps.xxhash ps.evdev ps.dbus-next
        ps.pygame-ce ps.pillow ps.jeepney ps.xlib ps.fastapi ps.uvicorn
      ]);
    in
    pkgs.runCommand "test-types" { nativeBuildInputs = [ python ]; } ''
      cd ${src}
      mypy --config-file mypy.ini --no-color-output --cache-dir $TMPDIR/mypy pkgs/*/*.py scripts/*.py
      touch $out
    '';

  romm-agent = unit "romm_agent" ../pkgs/romm-agent/romm_agent.py
    (pkgs.python3.withPackages (ps: [ ps.requests ps.cryptography ]));
  thunderstore = unit "thunderstore" ../pkgs/famidrive-thunderstore/famidrive_thunderstore.py pkgs.python3;
  steam-config = unit "steam_config" ../pkgs/famidrive-steam-config/famidrive_steam_config.py pkgs.python3;
  steam-offline = unit "steam_offline" ../pkgs/famidrive-steam-offline/famidrive_steam_offline.py pkgs.python3;
  battlenet = unit "battlenet" ../pkgs/famidrive-battlenet/famidrive_battlenet.py (pkgs.python3.withPackages (p: [ p.pyyaml ]));
  clonehero = unit "clonehero" ../pkgs/famidrive-clonehero/famidrive_clonehero.py pkgs.python3;
  kodi = unit "kodi" ../pkgs/famidrive-kodi/famidrive_kodi.py pkgs.python3;
  prism = unit "prism" ../pkgs/famidrive-prism/famidrive_prism.py pkgs.python3;
  ryujinx = unit "ryujinx" ../pkgs/famidrive-ryujinx/famidrive_ryujinx.py pkgs.python3;
  hardware = unit "hardware" ../pkgs/famidrive-hardware/famidrive_hardware.py pkgs.python3;

  # An Nvidia console: the proprietary driver, set up for gamescope.
  console-nvidia = expect "nvidia" {
    famidrive = {
      enable = true;
      players.alice = { };
      romm.enable = false;
      gpu = "nvidia";
    };
  } (c: [
    (check "Nvidia's driver, open kernel module, with modesetting for gamescope"
      (lib.elem "nvidia" c.services.xserver.videoDrivers && c.hardware.nvidia.open
        && c.hardware.nvidia.modesetting.enable))
    (check "the long-term kernel, which Nvidia's driver keeps up with"
      (c.boot.kernelPackages.kernel.version == pkgs.linuxPackages.kernel.version))
    (check "the boot check knows the console is set up for Nvidia"
      (lib.hasInfix "check nvidia" c.systemd.services.famidrive-hardware-check.serviceConfig.ExecStart))
    (check "no AMD or Intel driver in its initrd"
      (!(lib.elem "amdgpu" c.boot.initrd.kernelModules) && !(lib.elem "i915" c.boot.initrd.kernelModules)))
  ]);
  generators = unit "generators" ../pkgs/famidrive-generators/famidrive_generate.py pkgs.python3;
  picker = unit "picker" ../pkgs/famidrive-picker/famidrive_picker.py
    (pkgs.python3.withPackages (ps: [ ps.pygame-ce ]));

  toast = unit "toast" ../pkgs/famidrive-toast/famidrive_toast.py pkgs.python3;
  api = unit "api" ../pkgs/famidrive-api/famidrive_api.py
    (pkgs.python3.withPackages (ps: [ ps.fastapi ps.httpx ]));

  # The REST API and web client (#284): off unless a host turns it on;
  # on, a locked-down service of its own in the famidrive group, its
  # port open, and every player's name for the status.
  console-api = expect "api" {
    famidrive = {
      enable = true;
      romm.enable = false;
      players.alice.displayName = "Ally";
      api.enable = true;
    };
  } (c: let svc = c.systemd.services.famidrive-api; spec = builtins.fromJSON (builtins.unsafeDiscardStringContext
      (builtins.readFile (lib.last (lib.splitString " " svc.serviceConfig.ExecStart)))); in [
    (check "its own user, in the famidrive group, kept out of players' homes"
      (svc.serviceConfig.DynamicUser && svc.serviceConfig.SupplementaryGroups == [ "famidrive" ]
        && svc.serviceConfig.ProtectHome))
    (check "HTTPS with a certificate made on first start, and the port open"
      (spec.tls.cert == "/var/lib/famidrive-api/cert.pem" && svc.serviceConfig ? ExecStartPre
        && lib.elem 8443 c.networking.firewall.allowedTCPPorts))
    (check "the web client is served, and players go by their names"
      (lib.hasInfix "-famidrive-web-" spec.web && spec.players.alice == "Ally"))
  ]);
  console-api-off = expect "api-off" {
    famidrive = { enable = true; romm.enable = false; players.alice = { }; };
  } (c: [
    (check "no API unless a host turns it on"
      (!(c.systemd.services ? famidrive-api) && !(lib.elem 8443 c.networking.firewall.allowedTCPPorts)))
  ]);
  record = unit "record" ../pkgs/famidrive-record/famidrive_record.py pkgs.python3;
  status = unit "status" ../pkgs/famidrive-status/famidrive_status.py
    (pkgs.python3.withPackages (ps: [ ps.pygame-ce ]));
  pads = unit "pads" ../pkgs/famidrive-pads/famidrive_pads.py pkgs.python3;
  bluetooth = unit "bluetooth" ../pkgs/famidrive-bluetooth/famidrive_bluetooth.py pkgs.python3;
  network = unit "network" ../pkgs/famidrive-network/famidrive_network.py pkgs.python3;
  padmouse = unit "padmouse" ../pkgs/famidrive-padmouse/famidrive_padmouse.py pkgs.python3;
  quit = unit "quit" ../pkgs/famidrive-quit/famidrive_quit.py pkgs.python3;
  cheevos = unit "cheevos" ../pkgs/famidrive-cheevos/famidrive_cheevos.py
    (pkgs.python3.withPackages (ps: [ ps.requests ]));
  nexusmods = pkgs.runCommand "test-nexusmods" {
    nativeBuildInputs = [ (pkgs.python3.withPackages (ps: [ ps.requests ps.xxhash ps.pyyaml ])) pkgs.libarchive ];
  } ''
    export HOME=$TMPDIR
    python3 ${./nexusmods_test.py} ${../pkgs/famidrive-nexusmods/famidrive_nexusmods.py}
    touch $out
  '';

  # Nexus Mods for one player of two: their key, and their collections
  # downloaded in the background, as them.
  console-nexusmods = expect "nexusmods" {
    famidrive = {
      enable = true;
      romm.enable = false;
      guest.enable = true;
      players.alice.nexusmods.games."1091500" = {
        collection = { slug = "iszwwe"; revision = 481; };
        collections = [ { slug = "g0tcm4"; revision = 42; } ];
        mods = [ { id = 40335; file = 123456; } ];
        choices."WTNC Config" = [ "Cyberpunk THING" ];
      };
      players.alice.nexusmods.games."400" = {
        mods = [ { id = 1; file = 2; } ];
        domain = "portal";
      };
      players.bob = { };
    };
  } (c: [
    (check "an API key secret for the player with collections, owned by them, and none for the others"
      (c.sops.secrets ? "alice/nexusmods" && c.sops.secrets."alice/nexusmods".owner == "alice"
        && !(c.sops.secrets ? "bob/nexusmods") && !(c.sops.secrets ? "guest/nexusmods")))
    (check "their mods sync as them, at boot and whenever a rebuild changes them, without holding up the rebuild"
      (let svc = c.systemd.services.famidrive-nexusmods-alice; in
        svc.serviceConfig.User == "alice" && svc.serviceConfig.Type == "exec"
          && lib.hasInfix "famidrive-nexusmods sync" svc.serviceConfig.ExecStart
          && lib.elem "multi-user.target" svc.wantedBy && svc.restartTriggers != [ ]
          && c.systemd.timers ? famidrive-nexusmods-alice))
    (check "a player with no mods still has the service, to take out ones removed from the config, and no key"
      (let svc = c.systemd.services.famidrive-nexusmods-bob; in
        svc.serviceConfig.User == "bob" && !(c.systemd.timers ? famidrive-nexusmods-bob)
          && !(c.systemd.services ? famidrive-nexusmods-guest)))
    (check "xNVSE is pinned and handed over, for New Vegas lists"
      (let spec = builtins.fromJSON (builtins.unsafeDiscardStringContext (builtins.readFile (lib.last (lib.splitString " "
            c.systemd.services.famidrive-nexusmods-alice.serviceConfig.ExecStart)))); in
        lib.hasSuffix "nvse_6_4_9.7z" spec.extras.xnvse))
    (check "a GOG game's mods go in Lutris's copy first, as GOG's games are Lutris's by default"
      (let spec = builtins.fromJSON (builtins.unsafeDiscardStringContext (builtins.readFile (lib.last (lib.splitString " "
            c.systemd.services.famidrive-nexusmods-alice.serviceConfig.ExecStart)))); in
        spec.gog == "lutris"))
    (check "one collection and a list both work, the single one first"
      (let spec = builtins.fromJSON (builtins.unsafeDiscardStringContext (builtins.readFile (lib.last (lib.splitString " "
            c.systemd.services.famidrive-nexusmods-alice.serviceConfig.ExecStart)))); in
        map (x: x.slug) spec.games."1091500".collections == [ "iszwwe" "g0tcm4" ]
          && spec.games."1091500".choices."WTNC Config" == [ "Cyberpunk THING" ]))
    (check "single mods are handed over pinned by file, with the game's domain only where it's set"
      (let spec = builtins.fromJSON (builtins.unsafeDiscardStringContext (builtins.readFile (lib.last (lib.splitString " "
            c.systemd.services.famidrive-nexusmods-alice.serviceConfig.ExecStart)))); in
        spec.games."1091500".mods == [ { id = 40335; file = 123456; } ]
          && !(spec.games."1091500" ? domain) && spec.games."400".domain == "portal"))
    (check "a known game's mods load for the player who mods it, launcher skipped; the other player keeps the console's"
      (c.famidrive.steam.playerLaunchOptions.alice."1091500"
          == ''WINEDLLOVERRIDES="winmm,version=n,b" %command% --launcher-skip''
        && !(c.famidrive.steam.playerLaunchOptions ? bob)))
  ]);

  # A host's own launch options for a game FamiDrive knows, by its name:
  # those, for every player, mods or not.
  console-launch-options = expect "launch-options" {
    famidrive = {
      enable = true;
      romm.enable = false;
      steam.launchOptions."Cyberpunk 2077" = "%command%";
      players.alice.nexusmods.games."1091500".collection = { slug = "iszwwe"; revision = 481; };
      players.bob.nexusmods.games."1091500" = {
        collection = { slug = "iszwwe"; revision = 481; };
        launchOptions = "mine %command%";
      };
    };
  } (c: [
    (check "the host's, by name, over FamiDrive's modded ones; a player's own over both"
      (!(c.famidrive.steam.playerLaunchOptions ? alice)
        && c.famidrive.steam.playerLaunchOptions.bob."1091500" == "mine %command%"))
  ]);

  # Overlays: the console's positions, a player's own, MangoHud for one player.
  console-overlays = expect "overlays" {
    famidrive = {
      enable = true;
      romm.enable = false;
      guest.enable = true;
      overlays.toasts.position = "top-left";
      players.alice.overlays = {
        toasts = { position = "bottom-right"; hide = [ "progress" ]; };
        performance = { enable = true; position = "top-right"; };
      };
      players.bob.overlays.performance = {
        enable = true;
        layout = "row";
        show = [ "fps" "cpu" "gpu" "ram" "vram" ];
        settings = { font_size = 20; frame_timing = false; };
      };
      players.bob.overlays.voice = { enable = true; show = [ "members" "speaking" ]; };
    };
  } (c: let r = c.famidrive.overlays.resolved; in [
    (check "a player's own toast position and hidden kinds, the console's for the rest"
      (r.alice.toasts == { position = "bottom-right"; hide = [ "progress" ]; }
        && r.bob.toasts.position == "top-left" && r.guest.toasts.position == "top-left"))
    (check "MangoHud only for the players who turned it on, where they put it"
      (r.alice.performance.enable && !(r.guest.performance.enable)
        && lib.hasInfix "position=top-right" c.home-manager.users.alice.xdg.configFile."MangoHud/MangoHud.conf".text
        && !(c.home-manager.users.guest.xdg.configFile ? "MangoHud/MangoHud.conf")))
    (check "a player's own stats in one row, in their order, with their own settings"
      (let conf = c.home-manager.users.bob.xdg.configFile."MangoHud/MangoHud.conf".text; in
        lib.hasInfix "fps\ncpu_stats\ngpu_stats\nram\nvram\nhorizontal" conf
          && !(lib.hasInfix "gpu_temp" conf) && lib.hasInfix "font_size=20" conf
          && lib.hasInfix "frame_timing=0" conf && lib.hasInfix "legacy_layout=0" conf))
    (check "the toast daemon starts with every session"
      (lib.hasInfix "famidrive-toast daemon" c.famidrive.sessionSetup
        && lib.any (p: lib.getName p == "famidrive-toast") c.environment.systemPackages))
    (check "voice overlay: a player's own, top-right for the rest, who haven't turned it on"
      (r.bob.voice == { enable = true; position = "top-right"; show = [ "members" "speaking" ]; hideWhenIdle = true; }
        && !r.alice.voice.enable && r.alice.voice.position == "top-right"))
    (check "no Discord in the Guide menu when nobody has voice chat"
      (let spec = builtins.fromJSON (builtins.unsafeDiscardStringContext (builtins.readFile c.famidrive.overlays.toastSpec)); in
        spec.voice == null))
  ]);

  # Voice chat (#168): only a player who turns it on gets a client,
  # running the whole session hidden until "Discord" (the
  # Guide menu, Settings) raises it; their mic is set as the session's default input,
  # where they gave one. Discord's own app by default (its terms forbid
  # client mods); Vesktop for a player who asks for it (carol).
  console-voice = expect "voice" {
    famidrive = {
      enable = true;
      romm.enable = false;
      players.alice = { };
      players.bob.voice.discord = {
        enable = true;
        mic = "alsa_input.usb-Logitech_HD_Webcam_C920-02.analog-stereo";
      };
      players.carol.voice.discord = { enable = true; client = "vesktop"; };
    };
  } (c: [
    (check "bob gets the official app by default; carol asked for Vesktop; alice gets neither"
      (lib.any (p: lib.getName p == "discord") c.home-manager.users.bob.home.packages
        && !(lib.any (p: lib.getName p == "vesktop") c.home-manager.users.bob.home.packages)
        && lib.any (p: lib.getName p == "vesktop") c.home-manager.users.carol.home.packages
        && !(lib.any (p: lib.getName p == "discord") c.home-manager.users.carol.home.packages)
        && !(lib.any (p: lib.getName p == "discord" || lib.getName p == "vesktop") c.home-manager.users.alice.home.packages)))
    (check "bob's session starts his client hidden (gamescope-fg, not a client flag) and sets his mic; alice's doesn't mention it"
      (lib.hasInfix "bob)" c.famidrive.sessionSetup
        && lib.hasInfix "gamescope-fg --voice-start" c.famidrive.sessionSetup
        && lib.hasInfix "/bin/discord" c.famidrive.sessionSetup
        && !(lib.hasInfix "start-minimized" c.famidrive.sessionSetup)
        && lib.hasInfix "pactl set-default-source" c.famidrive.sessionSetup
        && lib.hasInfix "Logitech_HD_Webcam_C920" c.famidrive.sessionSetup
        && !(lib.hasInfix "alice)" c.famidrive.sessionSetup)))
    (check "carol's session starts Vesktop instead"
      (lib.hasInfix "carol)" c.famidrive.sessionSetup && lib.hasInfix "/bin/vesktop" c.famidrive.sessionSetup))
    (check "only bob gets a Discord entry, raising it without killing it on quit"
      (lib.hasInfix "discord-voice) exec" c.famidrive.systems.settings.command
        && lib.hasInfix "gamescope-fg --voice-show" c.famidrive.systems.settings.command
        && lib.hasInfix "discord-voice > \"$d/Discord.setting\"" c.home-manager.users.bob.home.activation.famidriveSettings.data
        && !(lib.hasInfix "discord-voice > \"$d/Discord.setting\"" c.home-manager.users.alice.home.activation.famidriveSettings.data)
        && lib.hasInfix "rm -f \"$d/Discord.setting\"" c.home-manager.users.alice.home.activation.famidriveSettings.data
        # Its name until 2026-12-14, cleared away.
        && lib.hasInfix "rm -f \"$d/Discord Voice Chat.setting\"" c.home-manager.users.bob.home.activation.famidriveSettings.data))
    (check "the Guide menu can raise and lower the client (shown only in a session running one)"
      (let spec = builtins.fromJSON (builtins.unsafeDiscardStringContext (builtins.readFile c.famidrive.overlays.toastSpec)); in
        lib.hasSuffix "/bin/gamescope-fg" spec.voice))
  ]);

  # PS3 online on its own (not online.enable): each player signed in to
  # RPCN with their own account, the guest not.
  console-ps3-online = expect "ps3-online" {
    famidrive = {
      enable = true;
      romm.enable = false;
      guest.enable = true;
      online.ps3.enable = true;
      players.alice.rpcn.username = "alice-ps3";
      players.bob = { };
    };
  } (c: let a = c.home-manager.users.alice.home.activation; in [
    (check "an RPCN password secret for each player, owned by them, none for the guest"
      (c.sops.secrets ? "alice/rpcn" && c.sops.secrets."alice/rpcn".owner == "alice"
        && c.sops.secrets ? "bob/rpcn" && !(c.sops.secrets ? "guest/rpcn")))
    (check "RPCS3 online through RPCN, on RPCS3's public server, as their own username"
      (a ? famidriveRpcn && lib.hasInfix "PSN status" a.famidriveRpcn.data && lib.hasInfix "RPCN" a.famidriveRpcn.data
        && lib.hasInfix "np.rpcs3.net" a.famidriveRpcn.data && lib.hasInfix "alice-ps3" a.famidriveRpcn.data
        && lib.hasInfix "famidrive-rpcn-password" a.famidriveRpcn.data))
    (check "bob's username is his RomM one; the guest isn't signed in"
      (lib.hasInfix "\"bob\"" c.home-manager.users.bob.home.activation.famidriveRpcn.data
        && !(c.home-manager.users.guest.home.activation ? famidriveRpcn)))
    (check "RPCN's peer-to-peer port is open; other systems' online stays off"
      (lib.elem 3658 c.networking.firewall.allowedUDPPorts && !(lib.elem 2626 c.networking.firewall.allowedUDPPorts)))
  ]);

  # Instrument adapters: out of Steam games and SuperTux, in SDL's form.
  console-instruments = expect "instruments" {
    famidrive = {
      enable = true;
      romm.enable = false;
      lanes = [ "roms" "steam" ];
      superTux.enable = true;
      controllers.instruments = [ "289B:0080" "12ba:0100" ];
      players.alice = { };
    };
  } (c: [
    (check "the list as SDL and Proton read it"
      (c.famidrive.controllers.sdlIgnoreDevices == "0x289b/0x0080,0x12ba/0x0100"))
  ]);

  # The idle timeout for the whole console, and a player who sets their own.
  console-controller-idle = expect "controller-idle" {
    famidrive = {
      enable = true;
      romm.enable = false;
      guest.enable = true;
      controllers.idleMinutes = 2;
      players.alice = { };
      players.bob.controllerIdleMinutes = null;
    };
  } (c: [
    (check "players and the guest get the console's timeout, unless they set their own"
      (c.famidrive.allPlayers.alice.controllerIdleMinutes == 2
        && c.famidrive.allPlayers.guest.controllerIdleMinutes == 2
        && c.famidrive.allPlayers.bob.controllerIdleMinutes == null))
  ]);

  # The boot screen at the TV's resolution from the start: the graphics
  # driver in the initrd, by famidrive.gpu.
  console-early-graphics = expect "early-graphics" {
    famidrive = { enable = true; romm.enable = false; players.alice = { }; };
  } (c: [
    (check "AMD's and Intel's drivers in the initrd for gpu = auto, with AMD's firmware"
      (lib.elem "amdgpu" c.boot.initrd.kernelModules && lib.elem "i915" c.boot.initrd.kernelModules
        && c.hardware.amdgpu.initrd.enable))
  ]);

  # Secure Boot through Limine (Fortnite's anti-cheat needs it), on a
  # host that still says systemd-boot from before, as INSTALLATION.md's
  # examples do.
  console-secure-boot = expect "secure-boot" {
    famidrive = { enable = true; romm.enable = false; players.alice = { }; boot.secureBoot.enable = true; };
  } (c: [
    (check "Limine signs itself, with keys made and enrolled on the first rebuild"
      (c.boot.loader.limine.enable && c.boot.loader.limine.secureBoot.enable
        && c.boot.loader.limine.secureBoot.autoGenerateKeys
        && c.boot.loader.limine.secureBoot.autoEnrollKeys.enable
        && lib.elem "--microsoft" c.boot.loader.limine.secureBoot.autoEnrollKeys.extraArgs))
    (check "Limine is the only boot menu, systemd-boot is off"
      (!c.boot.loader.systemd-boot.enable && !c.boot.loader.grub.enable
        && c.system.boot.loader.id == "limine"))
    (check "ten generations in the boot menu"
      (c.boot.loader.limine.maxGenerations == 10))
    (check "sbctl, for sbctl status"
      (lib.any (p: lib.getName p == "sbctl") c.environment.systemPackages))
  ]);

  # Fortnite's anti-cheat: CachyOS's signed kernel and boot menu, and the
  # rest of what EAC checks for (anticheat.nix).
  console-anticheat = expect "anticheat" {
    famidrive = {
      enable = true; romm.enable = false; players.alice = { }; guest.enable = true;
      boot.secureBoot.enable = true;
      antiCheat.enable = true;
    };
  } (c: [
    (check "CachyOS's EAC kernel, unchanged"
      (c.boot.kernelPackages.kernel.pname == "linux-cachyos-eac"
        && c.boot.kernelPackages.kernel == pkgs.cachyos-eac.linuxPackages-cachyos-eac.kernel))
    (check "EAC's kernel requirements on the kernel cmdline"
      (lib.all (p: lib.elem p c.boot.kernelParams) [
        "lockdown=integrity" "lsm=landlock,lockdown,yama,integrity,bpf" "module.sig_enforce=1"
        "sysctl.kernel.kexec_load_disabled=1" "iommu.passthrough=0" "intel_iommu=on" ]))
    (check "CachyOS's signed systemd-boot is the boot menu, not Limine"
      (c.boot.loader.systemd-boot.enable && !c.boot.loader.limine.enable
        && c.system.boot.loader.id == "systemd-boot"
        && lib.hasInfix "systemd-boot-cachyos-signed" c.boot.loader.systemd-boot.extraInstallCommands))
    (check "rebuilding adds CachyOS's CA to the db"
      (lib.hasInfix "famidrive-anticheat-enroll" c.boot.loader.systemd-boot.extraInstallCommands
        && lib.any (p: lib.getName p == "famidrive-anticheat-enroll") c.environment.systemPackages))
    (check "no out-of-tree drivers: xpadneo is off"
      (!c.famidrive.controllers.xpadneo && !c.hardware.xpadneo.enable && c.boot.extraModulePackages == [ ]))
    (check "Xbox pads over Bluetooth are joysticks for the session under hid-microsoft"
      (lib.any (p: builtins.pathExists "${p}/lib/udev/rules.d/70-famidrive-xbox-bluetooth.rules"
          && lib.hasInfix ''ATTRS{id/product}=="0b22", ENV{ID_INPUT_JOYSTICK}="1"''
            (builtins.readFile "${p}/lib/udev/rules.d/70-famidrive-xbox-bluetooth.rules"))
        c.services.udev.packages))
    (check "somewhere for EAC's installer to put its service"
      (lib.elem "d /usr/lib/systemd/system 0755 root root -" c.systemd.tmpfiles.rules
        && lib.elem "d /usr/lib/systemd/system/sockets.target.d 0755 root root -" c.systemd.tmpfiles.rules
        && lib.elem "d /usr/local/bin 0755 root root -" c.systemd.tmpfiles.rules))
    (check "Flatpak and a portal, for EAC to get out of the game's container"
      (c.services.flatpak.enable && c.xdg.portal.enable && c.programs.nix-ld.enable))
    (check "famidrive-anticheat-install, authorizing every player and the guest"
      (let tool = lib.findFirst (p: lib.getName p == "famidrive-anticheat-install") null c.environment.systemPackages;
           text = if tool == null then "" else builtins.unsafeDiscardStringContext (builtins.readFile "${tool}/bin/famidrive-anticheat-install");
       in lib.hasInfix "prod-fn" text && lib.hasInfix "alice" text && lib.hasInfix "guest" text))
  ]);

  # RetroAchievements for one player of two: their secret, their session
  # signing in, and the unlock watcher beside every RetroArch game.
  console-retroachievements = expect "retroachievements" {
    famidrive = {
      enable = true;
      romm.enable = false;
      guest.enable = true;
      lanes = [ "roms" "steam" "stores" ];   # Steam, Heroic and Lutris: systems with no emulator
      stores.gog = "heroic";   # for GOG's achievements through Comet
      players.alice.retroAchievements = { username = "alice-ra"; hardcore = true; };
      players.bob = { };
    };
  } (c: [
    (check "a password secret for the player with an account, owned by them, and none for the others"
      (c.sops.secrets ? "alice/retroachievements" && c.sops.secrets."alice/retroachievements".owner == "alice"
        && !(c.sops.secrets ? "bob/retroachievements") && !(c.sops.secrets ? "guest/retroachievements")))
    (check "their session signs in, nobody else's"
      (lib.hasInfix "alice) " c.famidrive.sessionSetup && lib.hasInfix "famidrive-cheevos setup" c.famidrive.sessionSetup
        && !(lib.hasInfix "bob) " c.famidrive.sessionSetup)))
    (check "PCSX2 starts without its setup wizard, with two pads mapped"
      (let a = c.home-manager.users.alice.home.activation.famidriveEmulators.data; in
        lib.hasInfix "SetupWizardIncomplete" a && lib.hasInfix "SDL-0/FaceSouth" a && lib.hasInfix "SDL-1/+RightTrigger" a))
    (check "RetroArch, PCSX2 and RPCS3 show nothing of their own over a game"
      (let a = c.home-manager.users.alice.home.activation.famidriveEmulators.data; in
        lib.hasInfix "video_font_enable" a && lib.hasInfix "cheevos_visibility_summary" a
          && lib.hasInfix "OsdMessagesPos" a && lib.hasInfix ''.Miscellaneous["Show trophy popups"] = false'' a))
    (check "the pads connected at launch are bound in Dolphin (gamepad ports) and Eden"
      (lib.hasInfix "famidrive-pads dolphin" c.famidrive.systems.gc.before
        && lib.hasInfix "famidrive-pads eden" c.famidrive.systems.switch.before
        && lib.hasInfix "famidrive-pads cemu" c.famidrive.systems.wiiu.before
        && lib.hasInfix "libSDL3.so.0" c.famidrive.systems.gc.before))
    (check "Cemu starts without its getting-started wizard"
      (lib.hasInfix "Cemu/settings.xml" c.home-manager.users.alice.home.activation.famidriveEmulators.data))
    (check "controller toasts instead of ES-DE's pop-ups"
      (lib.hasInfix "InputDeviceNotifications" c.home-manager.users.alice.home.activation.famidriveEsSettings.data))
    (check "Dolphin's own on-screen messages off, for every player (toasts instead)"
      (lib.all (u: lib.hasInfix "OnScreenDisplayMessages" c.home-manager.users.${u}.home.activation.famidriveEmulators.data) [ "alice" "bob" "guest" ]))
    (check "Heroic sends desktop notifications (not taken for Steam Deck Game Mode) and its games get the status screen; GOG games have the Comet watcher"
      (lib.hasInfix "XDG_CURRENT_DESKTOP=FamiDrive" c.famidrive.systems.desktop.command
        && lib.hasInfix "gamescope-fg --launcher \"$ROM\"" c.famidrive.systems.desktop.command
        && lib.hasInfix "XDG_CURRENT_DESKTOP=FamiDrive" c.famidrive.systems.epic.command
        && lib.hasInfix "/bin/heroic --fullscreen" c.famidrive.systems.epic.command
        && lib.hasInfix "*.gog)" c.famidrive.systems.desktop.before
        && lib.hasInfix "watch-comet" c.famidrive.systems.desktop.before
        && !(lib.hasInfix "*.amazon)" c.famidrive.systems.desktop.command)
        && !(lib.hasInfix "*.epic)" c.famidrive.systems.desktop.command)))
    (check "a store set to Heroic is Heroic's in Lutris's services too: off there"
      (lib.hasInfix "services gog False" c.home-manager.users.alice.home.activation.famidriveLutris.data
        && lib.hasInfix "services amazon True" c.home-manager.users.alice.home.activation.famidriveLutris.data))
    (check "Bluetooth pairing in Controllers, not Settings: entries written each session (old ones cleared from Settings), pair and forget launch"
      (lib.hasInfix "famidrive-bluetooth entries" c.famidrive.sessionSetup
        && lib.hasInfix "/roms/controllers" c.famidrive.sessionSetup
        && c.famidrive.systems.controllers.theme == "_default"
        && lib.hasInfix "famidrive-bluetooth pair" c.famidrive.systems.controllers.command
        && lib.hasInfix "famidrive-bluetooth forget" c.famidrive.systems.controllers.command
        && !(lib.hasInfix "famidrive-bluetooth" (c.famidrive.systems.settings.command or ""))))
    (check "RetroArch and Dolphin games have the unlock watcher; Eden's don't"
      (lib.hasInfix "famidrive-cheevos" c.famidrive.systems.psx.before
        && lib.hasInfix "--log-file" c.famidrive.systems.n64.command
        && lib.hasInfix "dolphin.log" c.famidrive.systems.gc.before
        && lib.hasInfix "dolphin.log" c.famidrive.systems.wii.before
        && !(lib.hasInfix "famidrive-cheevos" c.famidrive.systems.switch.before)))
  ]);

  # One person, ROMs only, no RomM: the smallest console.
  console-one-player = expect "one-player" {
    famidrive = {
      enable = true;
      players.alice = { };
      romm.enable = false;
      yarg.enable = true;
    };
  } (c: [
    (check "xpadneo for Xbox pads over Bluetooth, by default"
      c.hardware.xpadneo.enable)
    (check "a session reads Xbox pads through the kernel's driver, not SDL's Xbox HID driver"
      (let
        read = f: builtins.unsafeDiscardStringContext (builtins.readFile f);
        session = lib.head (builtins.match ".*(/nix/store/[a-z0-9]{32}-famidrive-session).*"
          (read c.services.greetd.settings.initial_session.command));
      in lib.hasInfix "export SDL_JOYSTICK_HIDAPI_XBOX=0" (read session)))
    (check "a boot screen in place of console text"
      (c.boot.plymouth.enable && c.boot.plymouth.theme == "bgrt"
        && lib.hasInfix "DeviceScale=2" c.boot.plymouth.extraConfig
        && lib.elem "quiet" c.boot.kernelParams && lib.elem "splash" c.boot.kernelParams))
    (check "AMD and Intel by default, Intel's video decoder included, newest kernel"
      (lib.any (p: lib.getName p == "intel-media-driver") c.hardware.graphics.extraPackages
        && c.services.xserver.videoDrivers != [ "nvidia" ]
        && c.boot.kernelPackages.kernel.version == pkgs.linuxPackages_latest.kernel.version))
    (check "YARG without Clone Hero still gets the console's songs"
      (c.systemd.services ? famidrive-clonehero-songs
        && !(lib.any (p: lib.getName p == "clonehero") c.environment.systemPackages)))
    (check "YARG reads the console's songs, then the player's own"
      (lib.hasInfix "/var/lib/famidrive/clonehero/songs"
        c.home-manager.users.alice.home.activation.famidriveYarg.data))
    (check "autologin as the only player" (c.services.greetd.settings.initial_session.user == "alice"))
    (check "no picker" (c.services.greetd.settings.default_session.user == "alice"))
    (check "Art Book Next starts new players on its list layout, Dark [Outline] and Slide, only when unset"
      (let d = c.home-manager.users.alice.home.activation.famidriveEsSettings.data; in
        lib.hasInfix "grep -q 'name=\"ThemeColorScheme\"'" d && lib.hasInfix "value=\"dark-outline\"" d
          && lib.hasInfix "gamelist-list-metadata-screenshot-marquee" d && lib.hasInfix "value=\"slide\"" d))
    (check "ES-DE's Quit menu (power off, reboot) is on"
      (lib.hasInfix "ShowQuitMenu" c.home-manager.users.alice.home.activation.famidriveEsSettings.data))
    (check "alice is a player" (lib.elem "famidrive" c.users.users.alice.extraGroups))
    (check "ES-DE reads alice's own ROM folder"
      (lib.hasInfix "/home/alice/.local/share/famidrive/roms" c.home-manager.users.alice.home.activation.famidriveEsSettings.data))
    (check "no RomM agent configs" (!(c.environment.etc ? "famidrive/romm/library.json")))
    (check "old builds are cleaned up weekly, two weeks kept"
      (c.nix.gc.automatic && c.nix.gc.options == "--delete-older-than 14d"
        && c.boot.loader.systemd-boot.configurationLimit == 10))
    (check "Secure Boot is off unless a host turns it on"
      (!c.boot.loader.limine.enable && c.boot.loader.systemd-boot.enable))
    (check "recordings are on by default: the recorder, and a Recordings system linked to ~/Recordings"
      (c.famidrive.systems ? recordings
        && c.famidrive.systems.recordings.extensions == [ ".mp4" ]
        && lib.any (p: lib.getName p == "famidrive-record") c.environment.systemPackages
        && lib.hasInfix "/home/alice/.local/share/famidrive/roms/recordings"
          c.home-manager.users.alice.home.activation.famidriveRecordings.data
        && lib.elem "famidriveRoms" c.home-manager.users.alice.home.activation.famidriveRecordings.after))
    (check "Art Book Next gets the Recordings system's logo and art, which it has none of"
      (c.famidrive.systems.recordings.theme == "recordings"
        && lib.length c.famidrive.esde.themeExtras == 1
        && lib.hasInfix "art-book-next-recordings" (toString (lib.head c.famidrive.esde.themeExtras))))
    (check "file sharing is on by default: each home over SMB, only to its owner, in Finder and Windows' Network"
      (c.services.samba.enable && c.services.samba.openFirewall
        && c.services.samba.settings.homes."valid users" == "%S"
        && c.services.samba.settings.homes."read only" == "no"
        && c.services.samba.settings.global."map to guest" == "never"
        && lib.hasInfix "fruit" c.services.samba.settings.global."vfs objects"
        && lib.hasInfix "_smb._tcp" c.services.avahi.extraServiceFiles.smb
        && !c.services.avahi.settings.publish.disable-publishing && c.services.samba-wsdd.enable))
    (check "no SMB passwords to set without a passwordFile"
      (!(c.systemd.services ? famidrive-smb-passwords)))
  ]);

  # famidrive.smb.enable = false: no file sharing at all.
  console-no-smb = expect "no-smb" {
    famidrive = {
      enable = true;
      players.alice = { };
      romm.enable = false;
      smb.enable = false;
    };
  } (c: [
    (check "no Samba" (!c.services.samba.enable))
    (check "no wsdd" (!c.services.samba-wsdd.enable))
    (check "no SMB in Bonjour" (!(c.services.avahi.extraServiceFiles ? smb)))
  ]);

  # famidrive.recordings = false: no recorder and no Recordings system.
  console-no-recordings = expect "no-recordings" {
    famidrive = {
      enable = true;
      players.alice = { };
      romm.enable = false;
      recordings = false;
    };
  } (c: [
    (check "no Recordings system" (!(c.famidrive.systems ? recordings)))
    (check "no recorder" (!(lib.any (p: lib.getName p == "famidrive-record") c.environment.systemPackages)))
    (check "no link to ~/Recordings" (!(c.home-manager.users.alice.home.activation ? famidriveRecordings)))
    (check "Art Book Next as it comes" (c.famidrive.esde.themeExtras == [ ]))
  ]);

  console-family = expect "family" familyHost (c:
    let
      picker = c.services.greetd.settings.default_session;
      pam = c.security.pam.services.greetd.rules.auth;
      bob = etcJson c "famidrive/romm/bob.json";
      library = etcJson c "famidrive/romm/library.json";
    in [
      (check "starts on the picker as greeter" (picker.user == "greeter" && lib.hasInfix "famidrive-picker" picker.command))
      (check "no autologin" (!(c.services.greetd.settings ? initial_session)))
      (check "the picker reads Xbox pads through the kernel's driver, not SDL's Xbox HID driver"
        (lib.hasInfix "export SDL_JOYSTICK_HIDAPI_XBOX=0"
          (builtins.unsafeDiscardStringContext (builtins.readFile (lib.last (lib.splitString " " picker.command))))))
      (check "players' RomM pictures go where the picker can read them, each player only their own"
        (lib.elem "d /var/lib/famidrive-picker/avatars 3775 greeter famidrive -" c.systemd.tmpfiles.rules))
      (check "Wi-Fi and Ethernet in Settings: entries each session, launched by famidrive-network, players may join networks"
        (lib.hasInfix "famidrive-network entries" c.famidrive.sessionSetup
          && lib.hasInfix "famidrive-network launch" c.famidrive.systems.settings.command
          && lib.hasInfix "org.freedesktop.NetworkManager." c.security.polkit.extraConfig))
      (check "a switch restarts the session when it changed" c.systemd.services.greetd.restartIfChanged)
      (check "an idle Bluetooth controller is switched off after 10 minutes by default, the guest's too"
        (c.famidrive.allPlayers.alice.controllerIdleMinutes == 10 && c.famidrive.allPlayers.guest.controllerIdleMinutes == 10))
      (check "each player's background Steam gets FamiDrive's Steam settings (Guide isn't Steam's) before it starts"
        (lib.all (u: lib.hasInfix "famidrive-steam-background-settings"
          c.home-manager.users.${u}.systemd.user.services.famidrive-steam-background.Service.ExecStartPre) [ "alice" "bob" ]))
      (check "no background Steam for a player who's never signed in to it here (it would hear Guide)"
        (lib.all (u: lib.hasInfix "famidrive-steam-signed-in"
          c.home-manager.users.${u}.systemd.user.services.famidrive-steam-background.Service.ExecCondition) [ "alice" "bob" ]))
      (check "the Guide menu freezes emulators and Steam games Steam marks single-player only, a host's lists first, and only blocks the rest, Lutris's and Epic's too"
        (let b = c.famidrive.systems.steam.before; in
          c.famidrive.systems.gc.guideMenu == "freeze" && c.famidrive.systems.steam.guideMenu == "block"
          && c.famidrive.systems.desktop.guideMenu == "block"
          && c.famidrive.systems.lutris.guideMenu == "block" && c.famidrive.systems.epic.guideMenu == "block"
          && lib.hasInfix "1091500|1172380) : ;;" b && lib.hasInfix "570) echo freeze > " b
          && lib.hasInfix "*) if famidrive-steam-offline \"$steam_app\"; then echo freeze > " b
          && lib.any (p: lib.getName p == "famidrive-steam-offline") c.environment.systemPackages))
      (check "a host's own cleanup choice wins" (c.nix.gc.options == "--delete-older-than 30d"))
      (check "Thunderstore mods are each player's own: BepInEx loads only in their Steam, Valheim's and Risk of Rain 2's known"
        (lib.hasInfix "famidrive-thunderstore" c.home-manager.users.alice.home.activation.famidriveThunderstore.data
          && lib.hasInfix "bbepis-BepInExPack" c.home-manager.users.alice.home.activation.famidriveThunderstore.data
          && !(c.home-manager.users.bob.home.activation ? famidriveThunderstore)
          && c.famidrive.steam.playerLaunchOptions.alice."892970" == "./start_game_bepinex.sh %command%"
          && lib.hasInfix "winhttp=n,b" c.famidrive.steam.playerLaunchOptions.alice."632360"
          && !(c.famidrive.steam.playerLaunchOptions ? bob)
          && !(c.famidrive.steam.launchOptions ? "892970")))
      (check "YARG can open rhythm-game hardware's hidraw devices (Raphnet among them)"
      (lib.any (p: lib.hasInfix "famidrive-instruments" (toString p)) c.services.udev.packages))
    (check "real Wii Remotes paired over Bluetooth can be opened by the player at the TV"
        (lib.any (p: lib.hasInfix "famidrive-wii-remotes" (toString p)) c.services.udev.packages))
    (check "a NAND title clears a leftover hand-off record before it starts"
        (lib.hasInfix "shared2/sys/NANDBOOTINFO" c.famidrive.systems.wii.command))
    (check "Wii Miis: the Mii Channel in the Wii list, Miis synced before and after every Wii game"
        (c.systemd.services ? famidrive-mii-channel
          && lib.hasInfix "--nand_title" c.famidrive.systems.wii.command
          && lib.hasInfix "save-pull wii-miis app:wii-miis" c.famidrive.systems.wii.before
          && lib.hasInfix "save-push wii-miis app:wii-miis" c.famidrive.systems.wii.after
          && (etcJson c "famidrive/romm/alice.json").apps ? wii-miis))
    (check "Space Cadet Pinball plays the owner's files from the library disk, none bundled"
        (lib.hasInfix "spacecadet)" c.famidrive.systems.ports.command
          && lib.hasInfix "/var/lib/famidrive/space-cadet-pinball" c.famidrive.systems.ports.command
          && lib.elem "d /var/lib/famidrive/space-cadet-pinball 2775 famidrive-library famidrive -" c.systemd.tmpfiles.rules))
    (check "every Tux game is in Desktop, its old Ports entry taken out"
        (lib.all (w: lib.hasInfix "${w})" c.famidrive.systems.desktop.command)
            [ "supertuxkart" "supertux" "supertuxparty" "supertuxadvance" "extremetuxracer" "tuxpaint" ]
          && lib.all (n: lib.hasInfix "${n}.port" c.home-manager.users.alice.home.activation.famidriveTux.data)
            [ "SuperTuxKart" "SuperTux" "SuperTux Party" "SuperTux Advance" "Extreme Tux Racer" "Tux Paint" ]
          && lib.hasInfix "/desktop/SuperTuxKart.port" c.home-manager.users.alice.home.activation.famidriveTux.data
          && lib.hasInfix "/ports/SuperTuxKart.port" c.home-manager.users.alice.home.activation.famidriveTux.data
          # SuperTux skips the guitar adapter; SuperTux Party gets mappings for the pads plugged in.
          && lib.hasInfix "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x289b/0x0080" c.famidrive.systems.desktop.command
          && lib.hasInfix "famidrive-pads sdl-mappings" c.famidrive.systems.desktop.command))
    (check "Ports holds only what plays the owner's own files"
        (lib.hasInfix "spacecadet)" c.famidrive.systems.ports.command
          && !(lib.hasInfix "supertuxkart)" c.famidrive.systems.ports.command)
          && c.famidrive.systems.desktop.theme == "desktop"))
    (check "osu! is in Desktop, and the player at the TV can use a pen tablet"
        (lib.hasInfix "osu)" c.famidrive.systems.desktop.command
          && lib.any (p: lib.getName p == lib.getName pkgs.opentabletdriver) c.services.udev.packages
          && lib.hasInfix "osu!.port" c.home-manager.users.alice.home.activation.famidriveOsu.data))
    (check "YARG is in Desktop next to Clone Hero, scores saved under its RomM entry"
        (lib.hasInfix "yarg)" c.famidrive.systems.desktop.command
          && lib.hasInfix "clonehero)" c.famidrive.systems.desktop.command
          && (etcJson c "famidrive/romm/alice.json").apps ? yarg))
      (check "a Switch game listed for Ryujinx runs there, its save bridged through Eden's"
        (lib.hasInfix "FAMIDRIVE_RYUJINX" c.famidrive.systems.switch.command
          && lib.hasInfix "famidrive-ryujinx save-in" c.famidrive.systems.switch.before
          && lib.hasInfix "famidrive-ryujinx save-out" c.famidrive.systems.switch.after
          && (etcJson c "famidrive/romm/library.json").ryujinxGames == [ "01006A800016E000" ]))
    (check "Ryujinx gets 8 GiB on its command line (it ignores Config.json's with --no-gui)"
      (lib.hasInfix "--dram-size MemoryConfiguration8GiB" c.famidrive.systems.switch.command))
      (check "Clone Hero is in Desktop, songs come down as the library"
        (c.famidrive.systems ? desktop
          && c.systemd.services.famidrive-clonehero-songs.serviceConfig.User == "famidrive-library"))
      (check "a Minecraft instance only for the players it's declared for"
        (lib.hasInfix ''"instances":{"Test Server"'' c.home-manager.users.alice.home.activation.famidriveMinecraft.data
          && lib.hasInfix ''"instances":{}'' c.home-manager.users.bob.home.activation.famidriveMinecraft.data
          && lib.hasInfix ''"instances":{}'' c.home-manager.users.guest.home.activation.famidriveMinecraft.data))
      (check "RomM systems' art is the library's, PC lanes' stays the player's"
        (lib.hasInfix "/var/lib/famidrive/media/gc" c.home-manager.users.bob.home.activation.famidriveRoms.data
          && !(lib.hasInfix "/var/lib/famidrive/media/steam" c.home-manager.users.bob.home.activation.famidriveRoms.data)
          && library.platforms == null))
      (check "Dolphin loads the library's texture packs, for every player"
        (lib.elem "d /var/lib/famidrive/textures 0755 famidrive-library famidrive -" c.systemd.tmpfiles.rules
          && lib.hasInfix "HiresTextures" c.home-manager.users.guest.home.activation.famidriveEmulators.data))
      (check "PlayStation's BIOS under the names SwanStation looks for"
        (lib.hasInfix "scph5501.bin" c.famidrive.sessionSetup))
      (check "RetroArch saves straight in saves/, where save sync looks"
        (lib.hasInfix "sort_savefiles_enable" c.home-manager.users.bob.home.activation.famidriveEmulators.data
          && c.famidrive.systems.psx.saveSync))
      (check "one Desktop system, for Minecraft and Clone Hero both; Ports' game list copied over once"
        (!(c.famidrive.systems ? minecraft)
          && lib.sort lib.lessThan c.famidrive.systems.desktop.extensions == [ ".port" ".prism" ]
          && lib.hasInfix "prismlauncher" c.famidrive.systems.desktop.command
          && lib.hasInfix "clonehero" c.famidrive.systems.desktop.command
          # Saving after a game is outside it, where a quit can't skip it.
          && lib.hasInfix "famidrive-clonehero played" c.famidrive.systems.desktop.after
          && !(lib.hasInfix "played" c.famidrive.systems.desktop.command)
          && lib.hasInfix "/ports/gamelist.xml\" \"$g/desktop/gamelist.xml" c.home-manager.users.bob.home.activation.famidriveDesktopFromPorts.data))
      (check "Clone Hero reads the console's songs and calibration"
        (lib.hasInfix "/var/lib/famidrive/clonehero/songs" c.home-manager.users.bob.home.activation.famidriveCloneHero.data
          && lib.hasInfix "200" c.home-manager.users.bob.home.activation.famidriveCloneHero.data))
      (check "Media has Kodi and Jellyfin, one entry each, for every player"
        (c.famidrive.systems.media.extensions == [ ".kodi" ".jellyfin" ]
          && lib.hasInfix "Kodi.kodi" c.home-manager.users.bob.home.activation.famidriveMedia.data
          && lib.hasInfix "Jellyfin.jellyfin" c.home-manager.users.guest.home.activation.famidriveMedia.data
          && lib.hasInfix "/media/movies" c.famidrive.systems.media.command))
      (check "Kodi has JellyCon on the console's Jellyfin, Up Next, and the console's own add-ons"
        (lib.hasInfix "plugin.video.jellycon" c.famidrive.systems.media.command
          && lib.hasInfix "https://jellyfin.example.org" c.famidrive.systems.media.command
          && !(lib.hasInfix "plugin.video.jellyfin" c.famidrive.systems.media.command)
          && lib.hasInfix "service.upnext" c.famidrive.systems.media.command
          && lib.hasInfix "service.subtitles.a4ksubtitles" c.famidrive.systems.media.command))
      (check "new players start at full volume"
        (c.services.pipewire.wireplumber.extraConfig.famidrive-volume."wireplumber.settings"."device.routes.default-sink-volume" == 1.0))
      (check "the TV session is a graphical session, so xdg-desktop-portal can start"
        (lib.elem "graphical-session.target" c.systemd.user.targets.famidrive-session.bindsTo
          && lib.hasInfix "systemctl --user stop famidrive-session.target"
            (builtins.readFile ../pkgs/famidrive-end-session/default.nix)))
      (check "players log in without a password from greetd"
        (pam.famidrive-player.enable && pam.famidrive-player.control == "sufficient"
          && pam.famidrive-player.order < pam.login.order))
      (check "an account per player and the guest"
        (lib.all (u: lib.elem "famidrive" c.users.users.${u}.extraGroups) [ "alice" "bob" "guest" ]))
      (check "the library has its own account" (c.users.users.famidrive-library.isSystemUser))
      (check "bob's token comes from sops; alice's is set by hand"
        (c.sops.secrets ? "bob/romm" && !(c.sops.secrets ? "alice/romm") && !(c.sops.secrets ? "guest/romm")))
      (check "the library pulls with the primary player's token"
        (c.systemd.services.romm-library-pull.serviceConfig.LoadCredential == "romm-token:/run/secrets/alice-token"
          && c.systemd.services.romm-library-pull.serviceConfig.User == "famidrive-library"))
      (check "library config holds no token" (library.tokenFile == null))
      (check "RomM keeps three versions of each save" (bob.saveHistory == 3))
      (check "the pull waits for the library disk and sets up its folders"
        (c.systemd.services.romm-library-pull.unitConfig.RequiresMountsFor == "/var/lib/famidrive"
          && lib.hasInfix "systemd-tmpfiles --create --prefix=/var/lib/famidrive"
            c.systemd.services.romm-library-pull.serviceConfig.ExecStartPre))
      (check "bob's agent config is his" (bob.owner == "bobby" && bob.gamelistDir == "/home/bob/ES-DE/gamelists"
        && bob.playerRoms == "/home/bob/.local/share/famidrive/roms"))
      (check "no agent config for the guest" (!(c.environment.etc ? "famidrive/romm/guest.json")))
      (check "save reconcile for each RomM player, not the guest"
        (c.systemd.timers ? romm-save-reconcile-alice && c.systemd.timers ? romm-save-reconcile-bob
          && !(c.systemd.timers ? romm-save-reconcile-guest)))
      (check "the reconcile timer pushes favorites to RomM, and never writes ES-DE's game lists"
        (lib.any (lib.hasSuffix "romm-agent favorites --push")
          c.systemd.services.romm-save-reconcile-bob.serviceConfig.ExecStart))
      (check "a favorite starred on the TV goes to RomM when ES-DE writes a RomM system's game list"
        (let paths = c.systemd.paths.romm-favorites-push-bob.pathConfig.PathChanged; in
          lib.elem "/home/bob/ES-DE/gamelists/gc/gamelist.xml" paths
          && lib.all (lib.hasPrefix "/home/bob/ES-DE/gamelists/") paths
          && lib.hasSuffix "romm-agent favorites --push"
            c.systemd.services.romm-favorites-push-bob.serviceConfig.ExecStart
          && c.systemd.services.romm-favorites-push-bob.serviceConfig.User == "bob"
          && !(c.systemd.paths ? romm-favorites-push-guest)))
      (check "a Steam menu generator per player"
        (lib.all (p: c.systemd.services ? "famidrive-gen-steam-${p}") [ "alice" "bob" "guest" ]))
      (check "Heroic gets the GE-Proton Steam has, as its default when it has none"
        (lib.hasInfix "GE-Proton-FamiDrive" c.home-manager.users.bob.home.activation.famidriveHeroicProton.data
          && lib.hasInfix "defaultSettings.wineVersion" c.home-manager.users.bob.home.activation.famidriveHeroicProton.data))
      (check "legendary has room to download a big Epic patch"
        (let d = c.home-manager.users.bob.home.activation.famidriveLegendaryMemory.data; in
          lib.hasInfix "legendaryConfig/legendary/config.ini" d
            && lib.hasInfix "Legendary" d && lib.hasInfix "max_memory" d && lib.hasInfix "4096" d))
      (check "by default Heroic runs only Epic, in the Epic system with Art Book Next's Epic art and Heroic's art and details"
        (c.famidrive.launchers.heroic == [ "epic" ]
          && c.famidrive.systems.epic.theme == "epic"
          && c.famidrive.systems.epic.extensions == [ ".epic" ".setting" ]
          && lib.hasInfix "runner=legendary" c.famidrive.systems.epic.command
          && !(lib.any (s: c.famidrive.systems ? ${s} || lib.elem ".${s}" c.famidrive.systems.desktop.extensions) [ "gog" "amazon" ])
          && lib.hasSuffix "/home/bob/.local/share/famidrive/roms epic" c.systemd.services.famidrive-gen-heroic-bob.serviceConfig.ExecStart
          && lib.hasSuffix " epic" c.systemd.services.famidrive-heroic-media-bob.serviceConfig.ExecStart))
      (check "Heroic's menu entries follow its installed-games files, per player, only for its stores"
        (toString c.systemd.paths.famidrive-gen-heroic-bob.pathConfig.PathChanged
          == "/home/bob/.config/heroic/legendaryConfig/legendary/installed.json"))
      (check "every other store goes through Lutris, in the Lutris system with Art Book Next's Lutris art"
        (c.famidrive.launchers.lutris == [ "amazon" "battlenet" "ea" "gog" "humble" "ubisoft" ]
          && c.famidrive.systems.lutris.theme == "lutris"
          && c.famidrive.systems.lutris.extensions == [ ".lutris" ".setting" ]
          && lib.hasInfix "gamescope-fg --launcher \"$ROM\"" c.famidrive.systems.lutris.command
          && lib.hasInfix "lutris:rungameid/" c.famidrive.systems.lutris.command
          && lib.hasInfix "/bin/famidrive-battlenet play \"$HOME/.local/share/lutris\"" c.famidrive.systems.lutris.command))
      (check "Install Battle.net is in the Lutris system until Lutris has Battle.net, and runs FamiDrive's installer"
        (lib.hasInfix "famidrive-generate launcher \"$HOME/.local/share/famidrive/roms/lutris\" \"Install Battle.net\" battlenet-install" c.famidrive.sessionSetup
          && lib.hasInfix "/bin/famidrive-battlenet installed \"$HOME/.local/share/lutris\"" c.famidrive.sessionSetup
          && lib.hasInfix "-battlenet.yml" c.famidrive.systems.lutris.command))
      (check "a game installed from Battle.net gets a Lutris entry after Lutris closes"
        (lib.hasInfix "/bin/famidrive-battlenet games \"$HOME/.local/share/lutris\"" c.famidrive.systems.lutris.after))
      (check "Lutris is at the TV's scale (1.5: GTK's 2, its text at 0.75 of that)"
        (let w = c.famidrive.lutris.text;
             lutrisBin = builtins.unsafeDiscardStringContext "${c.famidrive.lutris}/bin/lutris";
        in
          lib.hasInfix "GDK_SCALE=2" w && lib.hasInfix "GDK_DPI_SCALE=0.75" w
            && lib.hasInfix lutrisBin c.famidrive.systems.lutris.command
            && !(lib.hasInfix lutrisBin c.famidrive.systems.settings.command)))
      (check "Heroic is at the TV's scale, wherever it's started"
        (let heroicBin = builtins.unsafeDiscardStringContext "${c.famidrive.heroic}/bin/heroic";
        in
          lib.hasInfix "--force-device-scale-factor=1.5" c.famidrive.heroic.text
            && lib.hasInfix heroicBin c.famidrive.systems.epic.command))
      (check "Lutris's menu entries follow its database, per player"
        (lib.hasInfix "famidrive-generate lutris /home/bob/.local/share/lutris /home/bob/.local/share/famidrive/roms/lutris"
            c.systemd.services.famidrive-gen-lutris-bob.serviceConfig.ExecStart
          && toString c.systemd.paths.famidrive-gen-lutris-bob.pathConfig.PathChanged == "/home/bob/.local/share/lutris/pga.db"))
      (check "Lutris's art and details after each Lutris menu update"
        (c.systemd.services.famidrive-gen-lutris-bob.onSuccess == [ "famidrive-lutris-media-bob.service" ]
          && lib.hasSuffix "famidrive-generate lutris-media /home/bob/.local/share/lutris /home/bob/.local/share/famidrive/roms/lutris"
            c.systemd.services.famidrive-lutris-media-bob.serviceConfig.ExecStart))
      (check "Lutris's services are the stores it runs, Steam's off"
        (let a = c.home-manager.users.bob.home.activation.famidriveLutris.data; in
          lib.hasInfix "services gog True" a && lib.hasInfix "services battlenet True" a
            && lib.hasInfix "services egs False" a && lib.hasInfix "services steam False" a))
      (check "Lutris gets the GE-Proton Steam and Heroic have, pinned for umu, so a game's still in Sniper's container"
        (let a = c.home-manager.users.bob.home.activation.famidriveLutrisProton.data; in
          lib.hasInfix "GE-Proton-FamiDrive" a && lib.hasInfix "system.env.PROTONPATH" a
            && lib.hasInfix "FAMIDRIVE_PROTON_GE" a
            # Wine's own "ge-proton" sentinel must give way to "custom" with
            # umu-run itself as the path, or Lutris's wine runner resets
            # PROTONPATH to its own "fetch latest" sentinel before the pin
            # above is ever read. That path is famidrive's own wrapper
            # (named "umu-run" so Lutris's is_umu_path() still matches),
            # which drops a stale LD_LIBRARY_PATH and runs the real umu-run
            # under a bash that doesn't crash nested in Lutris's sandbox
            # (#211, #215).
            && lib.hasInfix "wine.version = \"custom\"" a
            && lib.hasInfix "custom_wine_path" a && lib.hasInfix "bin/umu-run" a))
      (check "Steam Settings, Heroic and Lutris top their stores' systems each session, and are out of Settings"
        (let s = c.famidrive.sessionSetup; sys = c.famidrive.systems; in
          lib.hasInfix "launcher \"$HOME/.local/share/famidrive/roms/steam\" 'Steam Settings' steam" s
          && lib.hasInfix "launcher \"$HOME/.local/share/famidrive/roms/epic\" 'Heroic Games Launcher' heroic" s
          && lib.hasInfix "launcher \"$HOME/.local/share/famidrive/roms/lutris\" Lutris lutris" s
          && lib.all (n: lib.elem ".setting" sys.${n}.extensions) [ "steam" "epic" "lutris" ]
          && lib.hasInfix "*.setting) exec" sys.steam.command && lib.hasInfix "--steam bigpicture" sys.steam.command
          && lib.hasInfix "/bin/heroic --fullscreen" sys.epic.command
          && lib.hasInfix "*.setting)" sys.lutris.command && lib.hasInfix "/bin/lutris\n" sys.lutris.command
          && !(lib.hasInfix "heroic" sys.settings.command) && !(lib.hasInfix "bigpicture" sys.settings.command)
          && lib.any (p: lib.getName p == "famidrive-generate") c.environment.systemPackages))
      (check "Steam's art and details after each Steam menu update, not before the session"
        (c.systemd.services.famidrive-gen-steam-alice.onSuccess == [ "famidrive-steam-media-alice.service" ]
          && !(lib.elem "display-manager.service" (c.systemd.services.famidrive-steam-media-alice.wantedBy or [ ]))))
      (check "the TV can power off and reboot without a password"
        (lib.hasInfix "org.freedesktop.login1.power-off" c.security.polkit.extraConfig
          && lib.hasInfix "isInGroup(\"famidrive\")" c.security.polkit.extraConfig))
      (check "the shared library is read-only to players"
        (lib.elem "d /var/lib/famidrive/roms 0755 famidrive-library famidrive -" c.systemd.tmpfiles.rules))
      (check "bob's SMB password from his passwordFile; alice's and the guest's aren't set"
        (let s = c.systemd.services.famidrive-smb-passwords.script; in
          lib.hasInfix "/run/secrets/bob-smb" s && lib.hasInfix "-s -a bob" s
            && !(lib.hasInfix "-a alice" s) && !(lib.hasInfix "-a guest" s)))
    ]);
}
