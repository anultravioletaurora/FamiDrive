# What Easy Anti-Cheat v2 on Linux asks of the console, for Fortnite (#258).
# Its checks are the Linux messages in the game's own
# EasyAntiCheat/Localization/en_us.cfg: Secure Boot, measured boot, a TPM
# 2.0, the IOMMU, the BPF LSM, kexec loading turned off, and lockdown at
# integrity. Found on the first console 2026-12-04, one at a time: each
# missing piece is an "Action Required" window in front of the game.
#
# Secure Boot alone isn't enough: EAC reads from the TPM's event log which
# certificates the firmware checked the boot menu and kernel against, and
# only accepts keys Epic trusts. Keys sbctl makes on the console aren't among
# them, so Limine (famidrive.boot.secureBoot) can't boot a game-ready
# kernel. CachyOS's EAC kernel and systemd-boot are signed with a CA Epic
# does accept (CachyOS's November 2026 release), so with this on the console
# boots those, unchanged, and the CA goes into the firmware's db beside
# the console's own keys and Microsoft's. The kernel's modules are signed with
# CachyOS's build key, so only in-tree modules (and CachyOS's own signed
# extras) load: no xpadneo, no xone.
#
# EAC also runs a service of its own on the host (easyanticheat_eos),
# which its installer puts in /usr/local/bin and /usr/lib/systemd/system
# as root, through pkexec. Nothing on the TV can answer pkexec, so an
# admin runs that install once over SSH (famidrive-anticheat-install).
{ config, lib, pkgs, ... }:

let
  cfg = config.famidrive;
  ac = cfg.antiCheat;
  eac = pkgs.cachyos-eac;
  kernelPackages = eac.linuxPackages-cachyos-eac;
  # Every player's account, the guest too: EAC's service only talks to
  # users in its list (/var/lib/easyanticheat_eos/authorizedusers).
  players = lib.mapAttrsToList (_: p: p.user) cfg.allPlayers;

  esp = config.boot.loader.efi.efiSysMountPoint;
  caCert = "${eac.cachyos-eac-signing-key}/cachyos-eac-ca.der";
  # The firmware's db, as the kernel shows it (EFI_IMAGE_SECURITY_DATABASE_GUID).
  dbVar = "/sys/firmware/efi/efivars/db-d719b2cb-3d3a-4596-a3bc-dad00e67656f";

  # Out-of-tree modules CachyOS builds and signs for this kernel; nothing
  # else can load under it.
  signedExtras = [ kernelPackages.r8125 ]
    ++ lib.optional config.hardware.nvidia.enabled (config.hardware.nvidia.package.open or null);

  install = pkgs.writeShellApplication {
    name = "famidrive-anticheat-install";
    runtimeInputs = [ pkgs.coreutils pkgs.findutils pkgs.systemd ];
    text = ''
      # Installs EAC's service once, as root, and lets every player use it.
      # EAC's installer isn't anywhere on disk: the game downloads it at
      # launch, runs it from /tmp for a few seconds, and deletes it. So
      # this waits for it, keeps a copy, and runs that.
      if [ "$(id -u)" != 0 ]; then
        echo "Run this with sudo." >&2
        exit 1
      fi
      if [ -x /usr/local/bin/easyanticheat_eos ]; then
        setup=/usr/local/bin/easyanticheat_eos
        echo "EAC's service is already installed; authorizing the players with it."
      else
        work=$(mktemp -d /root/famidrive-anticheat.XXXXXX)
        echo "Now launch Fortnite on the TV, and answer Yes when Easy Anti-Cheat asks to install."
        echo "Waiting for its installer (5 minutes)..."
        setup=""
        for _ in $(seq 1 3000); do
          found=$(find /tmp -maxdepth 2 -type f -name 'EasyAntiCheat_EOS_Setup*' -size +1M 2>/dev/null | head -n 1)
          if [ -n "$found" ] && cp "$found" "$work/EasyAntiCheat_EOS_Setup" 2>/dev/null; then
            setup="$work/EasyAntiCheat_EOS_Setup"
            break
          fi
          sleep 0.1
        done
        if [ -z "$setup" ]; then
          echo "Didn't see EAC's installer. Launch Fortnite and try again." >&2
          exit 1
        fi
        chmod 0700 "$setup"
        echo "Got it: $(sha256sum "$setup" | cut -d' ' -f1)"
        "$setup" install ${ac.productId} --uid="$(id -u ${lib.escapeShellArg (lib.head players)})"
      fi
      for user in ${lib.escapeShellArgs players}; do
        "$setup" authorizeuser --uid="$(id -u "$user")"
      done
      echo "Done. Launch Fortnite again."
    '';
  };

  # Adds CachyOS's CA to the firmware's db, once, signed with the console's
  # own KEK (sbctl's, from famidrive.boot.secureBoot). --append keeps
  # what's there: the console's keys, Microsoft's, the firmware's. This is
  # what CachyOS's eac-setup does for a console that already has its own
  # Secure Boot keys. sbctl doesn't check for duplicates, hence the check
  # first.
  enroll = pkgs.writeShellApplication {
    name = "famidrive-anticheat-enroll";
    runtimeInputs = [ pkgs.coreutils pkgs.gnugrep pkgs.sbctl ];
    text = ''
      if [ "$(id -u)" != 0 ]; then
        echo "Run this with sudo." >&2
        exit 1
      fi
      if [ ! -e ${dbVar} ]; then
        echo "No Secure Boot db to read (not booted with UEFI?); skipping CachyOS's CA." >&2
        exit 0
      fi
      if grep -aqF "CachyOS EAC CA" ${dbVar}; then
        echo "CachyOS's CA is already in the Secure Boot db."
        exit 0
      fi
      if [ ! -d /var/lib/sbctl/keys/KEK ]; then
        echo "No Secure Boot keys in /var/lib/sbctl to add CachyOS's CA with." >&2
        echo "Set up Secure Boot first (INSTALLATION.md, \"Secure Boot\")." >&2
        exit 1
      fi
      install -Dm644 ${caCert} /var/lib/sbctl/keys/custom/db/cachyos-eac-ca.der
      echo "Adding CachyOS's CA to the Secure Boot db..."
      sbctl enroll-keys --append --partial db --custom --ignore-immutable
      if grep -aqF "CachyOS EAC CA" ${dbVar}; then
        echo "Done."
      else
        echo "The db still doesn't list CachyOS's CA. See INSTALLATION.md, \"Fortnite\"." >&2
        exit 1
      fi
    '';
  };
in
{
  options.famidrive.antiCheat = {
    enable = lib.mkOption {
      type = lib.types.bool;
      default = false;
      example = true;
      description = ''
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
      '';
    };

    productId = lib.mkOption {
      type = lib.types.str;
      default = "prod-fn";
      internal = true;
      description = "EAC's product id for Fortnite, as its installer is given it at launch.";
    };
  };

  config = lib.mkIf (cfg.enable && ac.enable) {
    assertions = [
      {
        assertion = cfg.boot.secureBoot.enable;
        message = "famidrive.antiCheat needs famidrive.boot.secureBoot.enable: Easy Anti-Cheat won't run without Secure Boot, and CachyOS's CA is added with its keys.";
      }
      {
        assertion = config.boot.kernelPackages.kernel == kernelPackages.kernel && config.boot.kernelPatches == [ ];
        message = "famidrive.antiCheat boots CachyOS's signed EAC kernel, unchanged: leave boot.kernelPackages and boot.kernelPatches unset.";
      }
      {
        assertion = lib.all (p: lib.elem p signedExtras) config.boot.extraModulePackages;
        message = ''
          famidrive.antiCheat: CachyOS's EAC kernel only loads modules CachyOS signed, so these can't be used with it:
          ${lib.concatMapStringsSep ", " lib.getName (lib.filter (p: !lib.elem p signedExtras) config.boot.extraModulePackages)}.
          The usual ones: hardware.xpadneo (famidrive.controllers.xpadneo) and hardware.xone (famidrive.controllers.xboxWirelessAdapter).
        '';
      }
    ];

    boot.kernelPackages = kernelPackages;

    # The same list CachyOS's eac-setup puts on the kernel's command line.
    # mkAfter, so this lsm= is the last one (the kernel takes the last).
    boot.kernelParams = lib.mkAfter [
      "lockdown=integrity"
      "lsm=landlock,lockdown,yama,integrity,bpf"
      "iommu.passthrough=0"
      # EAC checks for this one on AMD too (its message names both).
      "intel_iommu=on"
      "module.sig_enforce=1"
      "sysctl.kernel.kexec_load_disabled=1"
    ];

    # The boot menu: systemd-boot, with CachyOS's signed binary in place
    # of nixpkgs' own after every install. nixpkgs' bootctl only puts its
    # own binary back when it's newer than the one installed, and this
    # puts CachyOS's back straight after. Nothing here signs anything:
    # the kernel is copied to the ESP byte for byte, and the initrd isn't
    # checked by the firmware.
    boot.loader.systemd-boot = {
      enable = lib.mkForce true;
      configurationLimit = lib.mkDefault 10;
      extraInstallCommands = ''
        for f in ${esp}/EFI/systemd/systemd-bootx64.efi ${esp}/EFI/BOOT/BOOTX64.EFI; do
          ${pkgs.coreutils}/bin/install -Dm644 ${eac.systemd-boot-cachyos-signed}/systemd-bootx64.efi "$f"
        done
        # CachyOS's CA in the db, or the firmware refuses the files above.
        ${enroll}/bin/famidrive-anticheat-enroll \
          || echo "famidrive: CachyOS's CA isn't in the Secure Boot db yet; the EAC boot won't start with Secure Boot on." >&2
      '';
    };
    boot.loader.limine.enable = lib.mkForce false;
    boot.loader.grub.enable = lib.mkForce false;

    # EAC's installer writes its units and binary into /usr, creating only
    # the last directory of each path. NixOS has neither.
    systemd.tmpfiles.rules = [
      "d /usr/lib/systemd/system 0755 root root -"
      "d /usr/lib/systemd/system/sockets.target.d 0755 root root -"
      "d /usr/local/bin 0755 root root -"
    ];

    # EAC's installer starts inside the game's container (umu's
    # pressure-vessel) and reruns itself on the host with flatpak-spawn
    # --host, which needs Flatpak's session helper. Flatpak needs a
    # portal; GTK's is the small one.
    services.flatpak.enable = true;
    xdg.portal = {
      enable = true;
      extraPortals = [ pkgs.xdg-desktop-portal-gtk ];
      config.common.default = lib.mkDefault "gtk";
    };
    # easyanticheat_eos is linked against /lib64/ld-linux-x86-64.so.2 and
    # libsystemd; nix-ld's default libraries have it.
    programs.nix-ld.enable = true;

    environment.systemPackages = [ install enroll ];
  };
}
