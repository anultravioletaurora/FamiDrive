# What Easy Anti-Cheat v2 on Linux asks of the box, for Fortnite (#258).
# Its checks are the Linux messages in the game's own
# EasyAntiCheat/Localization/en_us.cfg: Secure Boot, measured boot, a TPM
# 2.0, the IOMMU, the BPF LSM, kexec loading turned off, and lockdown at
# integrity. Found on the first box 2026-12-04, one at a time: each
# missing piece is an "Action Required" window in front of the game.
#
# EAC also runs a service of its own on the host (easyanticheat_eos),
# which its installer puts in /usr/local/bin and /usr/lib/systemd/system
# as root, through pkexec. Nothing on the TV can answer pkexec, so an
# admin runs that install once over SSH (famidrive-anticheat-install).
{ config, options, lib, pkgs, ... }:

let
  cfg = config.famidrive;
  ac = cfg.antiCheat;
  kernelPackages = config.boot.kernelPackages;
  # Every player's account, the guest too: EAC's service only talks to
  # users in its list (/var/lib/easyanticheat_eos/authorizedusers).
  players = lib.mapAttrsToList (_: p: p.user) cfg.allPlayers;

  # The kernel image with every module's certificate written into it.
  # nixpkgs (26.11) signs each module with a certificate of its own and
  # only adds them to the image in this separate step; the image NixOS
  # boots by default has none (system_extra_cert_used = 0, read from its
  # vmlinux). That's fine until lockdown is on: then every module's
  # signature has to check out, none does, and the box stops at "Load
  # Kernel Modules" with no keyboard. Found on the first box 2026-12-04.
  signedImage = kernelPackages.rebuildImage {
    modulesTree = config.system.modulesTree;
  };
  image = "${signedImage}/${config.system.boot.loader.kernelFile}";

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
in
{
  options.famidrive.antiCheat = {
    enable = lib.mkOption {
      type = lib.types.bool;
      default = false;
      example = true;
      description = ''
        Set the box up for Easy Anti-Cheat v2 on Linux, which Fortnite
        uses. It needs Secure Boot (`famidrive.boot.secureBoot.enable`),
        and turns on what else it checks for: kernel lockdown at
        "integrity", kexec loading off, the IOMMU translating (not
        passing through), Flatpak (EAC's installer gets out of the game's
        sandbox through it) and nix-ld (its service is a plain Linux
        program). Lockdown means a kernel module only loads with a
        signature the kernel trusts, so the box boots a kernel image with
        its modules' certificates in it. It also blocks hibernation.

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
    assertions = [{
      assertion = cfg.boot.secureBoot.enable;
      message = "famidrive.antiCheat needs famidrive.boot.secureBoot.enable: Easy Anti-Cheat won't run without Secure Boot.";
    }];

    boot.kernelParams = [
      "lockdown=integrity"
      "sysctl.kernel.kexec_load_disabled=1"
      "iommu.passthrough=0"
      # EAC checks for this one on AMD too (its message names both).
      "intel_iommu=on"
    ];

    # The image above, in place of the default one. The boot menu
    # (Limine) takes the kernel from the bootspec, boot.json, which
    # nixpkgs writes from kernelPackages.kernel after everything else, so
    # the kernel there is swapped as it's written. Found on the first box
    # 2026-12-04: with only $out/kernel changed, Limine still booted the
    # image without certificates.
    system.systemBuilderCommands = lib.mkAfter ''
      ln -sfn ${image} $out/kernel
    '';
    boot.bootspec.writer = lib.mkForce ''
      ${options.boot.bootspec.writer.default}
      ${pkgs.buildPackages.jq}/bin/jq --sort-keys --arg kernel ${image} \
        '."org.nixos.bootspec.v1".kernel = $kernel' $out/boot.json > $out/boot.json.signed
      mv $out/boot.json.signed $out/boot.json
    '';

    # EAC's installer writes its units and binary into /usr, creating only
    # the last directory of each path. NixOS has neither.
    systemd.tmpfiles.rules = [
      "d /usr/lib/systemd/system 0755 root root -"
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

    environment.systemPackages = [ install ];
  };
}
