# Minecraft instances declared in Nix (pc-games.md). Prism Launcher still
# runs them and owns everything else about them (worlds, settings, mods
# added by hand); this sets up what a console should come with: the Minecraft
# and Fabric versions, the mods, Java, and the servers to show or join.
#
# The Microsoft account isn't here: Prism's sign-in is a one-time step on
# each console, and its tokens aren't something to put in a Nix store.
{ config, lib, pkgs, ... }:

let
  inherit (lib) mkOption types;
  cfg = config.famidrive;
  hasLane = l: lib.elem l cfg.lanes;

  # Controller support: Controlify and what it needs, per Minecraft
  # version. Pinned here, so a version not listed needs its mods given by
  # hand (`mods`) until it's added.
  modrinth = name: url: sha512: pkgs.fetchurl { inherit name url sha512; };
  controllerMods = {
    "26.2" = [
      (modrinth "controlify-4.1.0+mc26.2-universal.jar"
        "https://cdn.modrinth.com/data/DOUdJVEm/versions/MqkosCpQ/controlify-4.1.0%2Bmc26.2-universal.jar"
        "c9e0a3239977fc7ddd7cae9b1fab95186c56e984db4c75117a5b35e75a6dbda3e4e5ed83f4788c168a5e8945464d959ac6053a7b73610da3cdd95e5809a0527f")
      (modrinth "fabric-api-0.161.2+26.2.jar"
        "https://cdn.modrinth.com/data/P7dR8mSH/versions/DObWGuFb/fabric-api-0.161.2%2B26.2.jar"
        "65591eb493e3061a1b1a626ccd97af6f40cf7d5884eea1a7ec98200b026028090ab9b922ad1f4287a1e4ada213979f928467dc474ad70e655c1a48ef462f8271")
      (modrinth "yet_another_config_lib_v3-3.9.12+26.2-fabric.jar"
        "https://cdn.modrinth.com/data/1eAoo2KR/versions/xfGPVxlw/yet_another_config_lib_v3-3.9.12%2B26.2-fabric.jar"
        "9c6681d945cd64d6f6c9e11ddaf30d7b9dfa767f4cc567bc4c11111513eadd984a27cffb490d3eaf40ca4ab51097a983c397b4fb91b8cdaedb3b926a62396032")
    ];
  };

  instance = types.submodule ({ name, config, ... }: {
    options = {
      minecraft = mkOption {
        type = types.str;
        example = "26.2";
        description = "Minecraft version.";
      };

      fabricLoader = mkOption {
        type = types.nullOr types.str;
        default = if config.controller then "0.20.1" else null;
        defaultText = lib.literalMD ''`"0.20.1"` when `controller` is on, else `null`'';
        description = "Fabric Loader version, or null for vanilla Minecraft (no mods).";
      };

      controller = mkOption {
        type = types.bool;
        default = true;
        description = ''
          Play with a controller: adds Controlify (and Fabric API and
          YACL, which it needs). Needs Fabric, and a Minecraft version
          FamiDrive has these pinned for.
        '';
      };

      mods = mkOption {
        type = types.listOf types.path;
        default = [ ];
        example = lib.literalExpression ''[ (pkgs.fetchurl { name = "sodium.jar"; url = "…"; sha512 = "…"; }) ]'';
        description = "More mod jars. Mods added by hand in Prism stay as well.";
      };

      servers = mkOption {
        type = types.listOf (types.submodule {
          options = {
            name = mkOption { type = types.str; };
            address = mkOption { type = types.str; example = "mc.example.org"; };
          };
        });
        default = [ ];
        description = "Servers in the multiplayer list. Servers added in-game stay.";
      };

      join = mkOption {
        type = types.nullOr types.str;
        default = null;
        example = "mc.example.org";
        description = ''
          A server to join straight from launch, skipping the title screen:
          picking the instance in ES-DE drops you into that server.
        '';
      };

      java = mkOption {
        type = types.package;
        default = pkgs.jdk25;
        defaultText = lib.literalExpression "pkgs.jdk25";
        description = "Java to run it with. Minecraft 26 needs 25; older versions want older ones (1.20.5 to 1.21: jdk21).";
      };

      players = mkOption {
        type = types.listOf types.str;
        default = lib.attrNames cfg.players;
        defaultText = lib.literalMD "every player (not the guest)";
        example = [ "alice" ];
        description = ''
          The players (`famidrive.players`) who get this instance. Each
          plays with their own Microsoft account, signed in once in their
          own Prism. A player no longer listed loses the instance from
          their Desktop; it's moved aside, worlds and all, not deleted.
        '';
      };

      memory = mkOption {
        type = types.nullOr types.ints.positive;
        default = null;
        example = 6144;
        description = "Most memory Minecraft may use, in MiB. null: Prism's setting.";
      };
    };
  });

  spec = player: {
    root = "~/.local/share/PrismLauncher";
    launcher = {
      # Prism's window closes once the game is up, and Prism quits when the
      # game does, so ES-DE comes back when Minecraft is closed.
      CloseAfterLaunch = "true";
      QuitAfterGameStop = "true";
      # Each instance sets its own Java; no first-run Java wizard.
      IgnoreJavaWizard = "true";
    };
    instances = lib.mapAttrs (_: i: {
      inherit (i) minecraft fabricLoader servers join memory;
      java = "${i.java}/bin/java";
      mods = map toString (lib.optionals i.controller controllerMods.${i.minecraft} ++ i.mods);
    }) (lib.filterAttrs (_: i: lib.elem player i.players) cfg.minecraft.instances);
    # Every instance this console declares, anyone's: one of these in a
    # player's Prism is FamiDrive's, even from before it was marked.
    declared = lib.attrNames cfg.minecraft.instances;
  };
in
{
  options.famidrive.minecraft.instances = mkOption {
    type = types.attrsOf instance;
    default = { };
    example = lib.literalExpression ''
      {
        "Friends Server" = {
          minecraft = "26.2";
          servers = [ { name = "Friends"; address = "mc.example.org"; } ];
          join = "mc.example.org";
        };
      }
    '';
    description = ''
      Prism Launcher instances this console comes with, by the name ES-DE shows.
      Instances not listed here are left alone.
    '';
  };

  # On with the lane, not only while instances are declared: a player who
  # loses their last instance still has it moved out of their Desktop.
  config = lib.mkIf (cfg.enable && hasLane "minecraft") {
    assertions = lib.concatLists (lib.mapAttrsToList (name: i: [
      {
        assertion = !i.controller || i.fabricLoader != null;
        message = "famidrive.minecraft.instances.\"${name}\": controller support needs Fabric (fabricLoader).";
      }
      {
        assertion = !i.controller || controllerMods ? ${i.minecraft};
        message = ''
          famidrive.minecraft.instances."${name}": FamiDrive has no controller mods pinned for
          Minecraft ${i.minecraft} (it has: ${lib.concatStringsSep ", " (lib.attrNames controllerMods)}).
          Set controller = false and add Controlify for that version to `mods` yourself.
        '';
      }
      {
        assertion = lib.all (p: cfg.players ? ${p}) i.players;
        message = "famidrive.minecraft.instances.\"${name}\".players: no such player (${lib.concatStringsSep ", " (lib.filter (p: !(cfg.players ? ${p})) i.players)}).";
      }
    ]) cfg.minecraft.instances);

    famidrive.playerHome = { lib, famidrivePlayer, ... }: {
      home.activation.famidriveMinecraft = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
        ${pkgs.famidrive-prism}/bin/famidrive-prism ${lib.escapeShellArg (builtins.toJSON (spec famidrivePlayer.name))}
      '';
    };
  };
}
