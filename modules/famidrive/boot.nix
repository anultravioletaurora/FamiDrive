# A boot screen instead of the kernel's and systemd's console text, from
# just after the boot menu (where a generation is still picked) until the
# TV's session takes over. Plymouth draws it; a FamiDrive boot animation
# later is just a Plymouth theme (frames or a script).
{ config, lib, pkgs, ... }:

let
  inherit (lib) mkOption mkEnableOption types;
  cfg = config.famidrive;
  splash = cfg.boot.splash;
  # Plymouth only has pre-rendered images for whole numbers 1-4; round
  # and clamp famidrive.display.scale (a Chromium scale factor too) into that.
  plymouthScale = lib.max 1 (lib.min 4 (builtins.floor (cfg.display.scale * 1.0 + 0.5)));
in
{
  imports = [
    (lib.mkRemovedOptionModule [ "famidrive" "boot" "splash" "scale" ] "Shared with the Electron UI scale now: famidrive.display.scale.")
  ];

  options.famidrive.boot.splash = {
    enable = mkEnableOption "a boot screen (Plymouth) in place of the kernel's text while the console starts" // {
      default = true;
    };

    theme = mkOption {
      type = types.str;
      default = "bgrt";
      example = "spinner";
      description = ''
        The Plymouth theme. `"bgrt"` (the default) shows the computer's
        own logo with a spinner, when its firmware provides a logo (not
        every PC's does; the spinner alone shows otherwise). `"spinner"`
        is the same without the logo. A theme from another package needs it in
        `themePackages` too.
      '';
    };

    earlyGraphics = mkOption {
      type = types.bool;
      default = true;
      description = ''
        Load the graphics driver in the initrd (by `famidrive.gpu`: AMD,
        Intel, or both for `"auto"`), so the boot screen is drawn at the
        TV's own resolution from the start. Without it, the boot screen
        starts on the firmware's low-resolution framebuffer, scaled up
        by `famidrive.display.scale`, until the driver loads from the
        system disk. Found on both test consoles 2026-10-10: a blocky
        spinner for the first 13 seconds. Costs a larger initrd (the
        driver and its firmware).
      '';
    };

    themePackages = mkOption {
      type = types.listOf types.package;
      default = [ ];
      example = lib.literalExpression ''[ (pkgs.adi1090x-plymouth-themes.override { selected_themes = [ "rings" ]; }) ]'';
      description = "Packages with more Plymouth themes, for `theme`.";
    };
  };

  options.famidrive.boot.secureBoot.enable = mkOption {
    type = types.bool;
    default = false;
    example = true;
    description = ''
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
    '';
  };

  config = lib.mkMerge [
    # With famidrive.antiCheat on, CachyOS's signed systemd-boot is the
    # boot menu instead (anticheat.nix). The keys made here stay in
    # /var/lib/sbctl and the firmware either way.
    (lib.mkIf (cfg.enable && cfg.boot.secureBoot.enable && !cfg.antiCheat.enable) {
      boot.loader.limine = {
        enable = true;
        secureBoot = {
          enable = true;
          # Keys on the first rebuild with no setup by hand, so a setup
          # screen could turn this on. nixpkgs only enrolls them on the
          # rebuild that makes them, and goes on if enrolling fails
          # (firmware not in Setup Mode); `sbctl enroll-keys -m -f`
          # enrolls them later.
          autoGenerateKeys = lib.mkDefault true;
          autoEnrollKeys.enable = lib.mkDefault true;
        };
      };
      # One boot menu: a host's systemd-boot from before Secure Boot
      # (as in INSTALLATION.md's examples) would install its own,
      # unsigned, and both set system.build.installBootLoader.
      boot.loader.systemd-boot.enable = lib.mkForce false;
      boot.loader.grub.enable = lib.mkForce false;
      # `sbctl status` and `sbctl verify`, to check the keys and what's
      # signed.
      environment.systemPackages = [ config.boot.loader.limine.secureBoot.sbctl ];
    })
    (lib.mkIf (cfg.enable && cfg.boot.secureBoot.enable && cfg.antiCheat.enable) {
      environment.systemPackages = [ pkgs.sbctl ];
    })
    (lib.mkIf (cfg.enable && splash.enable) {
      boot.plymouth = {
        enable = true;
        inherit (splash) theme themePackages;
        extraConfig = "DeviceScale=${toString plymouthScale}";
      };
      # Plymouth starts in the initrd, which is always systemd's since
      # 26.11. The graphics driver goes there too, so that start is at
      # the TV's resolution (earlyGraphics). Nvidia's driver isn't loaded early here.
      boot.initrd.kernelModules = lib.mkIf splash.earlyGraphics (
        lib.optionals (lib.elem cfg.gpu [ "auto" "amd" ]) [ "amdgpu" ]
        ++ lib.optionals (lib.elem cfg.gpu [ "auto" "intel" ]) [ "i915" ]);
      hardware.amdgpu.initrd.enable = lib.mkIf (splash.earlyGraphics && lib.elem cfg.gpu [ "auto" "amd" ]) true;
      # No text over the splash: the kernel's messages, systemd's status
      # lines and udev's. A failed boot still shows them, and Esc on the
      # splash shows them too.
      boot.kernelParams = [ "quiet" "splash" "udev.log_priority=3" "rd.udev.log_level=3" "systemd.show_status=auto" ];
      boot.consoleLogLevel = lib.mkDefault 3;
    })
  ];
}
