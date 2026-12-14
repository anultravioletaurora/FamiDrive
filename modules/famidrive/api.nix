# The console's REST API and its web client (#284): famidrive-api, a
# system service that reads what's on the TV, the controllers and the
# NixOS generations, and serves the web client (pkgs/famidrive-web) from
# the same port. It only reads for now; changing settings comes with
# famidrive.json (#156).
#
# A client pairs with a code the console shows on the TV, and gets a
# token for every request after. The service runs as a user of its own
# (DynamicUser) in the famidrive group, which can reach each session's
# toast daemon (/run/famidrive-toast): that's how it shows a pairing code
# and asks what's on screen. It never sees inside a player's home or
# runtime folder.
#
# HTTPS with a certificate the console makes for itself on first start,
# in the service's state folder: tokens don't cross the home network in
# the clear. A browser warns about a certificate it doesn't know once,
# the first time it opens the page.
{ config, lib, pkgs, ... }:

let
  inherit (lib) mkOption types;
  cfg = config.famidrive;
  api = cfg.api;
  state = "/var/lib/famidrive-api";
  spec = pkgs.writeText "famidrive-api.json" (builtins.toJSON {
    listen = api.listenAddress;
    inherit (api) port;
    tls = if api.https then { cert = "${state}/cert.pem"; key = "${state}/key.pem"; } else null;
    inherit state;
    web = "${pkgs.famidrive-web}";
    toasts = "/run/famidrive-toast";
    players = lib.mapAttrs' (_: p: lib.nameValuePair p.user p.displayName) cfg.allPlayers;
    profiles = "/nix/var/nix/profiles";
    # How full each is, on the System screen. Folders on one disk show
    # as one. Players' homes are left out: ProtectHome hides /home.
    disks = { System = "/"; Library = cfg.dataDir; }
      // lib.mapAttrs' (system: folder: lib.nameValuePair "ROMs (${system})" folder) cfg.localRoms;
  });
  # A self-signed certificate, made once and kept: a phone that has
  # accepted it once isn't asked again after a rebuild.
  certificate = pkgs.writeShellScript "famidrive-api-certificate" ''
    set -eu
    cd "$STATE_DIRECTORY"
    [ -s cert.pem ] && [ -s key.pem ] && exit 0
    ${pkgs.openssl}/bin/openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
      -days 3650 -subj "/CN=${config.networking.hostName}" \
      -addext "subjectAltName=DNS:${config.networking.hostName},DNS:${config.networking.hostName}.local" \
      -keyout key.pem -out cert.pem
    chmod 600 key.pem
  '';
in
{
  options.famidrive.api = {
    enable = mkOption {
      type = types.bool;
      default = false;
      description = ''
        The console's REST API, and the web client it serves: open
        `https://<console>:<port>` on a phone or computer on the home
        network, and pair it with a code the console shows on the TV.
        It shows what's on the TV, the controllers and their batteries,
        how full the disks are, the console's updates (NixOS
        generations) and the devices paired with it. Only reading for now: nothing it does changes
        the console. The API is under `/api/v1/`, with its OpenAPI spec
        at `/api/v1/openapi.json`.
      '';
    };
    port = mkOption {
      type = types.port;
      default = 8443;
      description = "The port the API and the web client are on.";
    };
    listenAddress = mkOption {
      type = types.str;
      default = "0.0.0.0";
      example = "192.168.1.20";
      description = ''
        The address to listen on. Every address by default; the
        firewall (`openFirewall`) decides who can reach it.
      '';
    };
    openFirewall = mkOption {
      type = types.bool;
      default = true;
      description = ''
        Open `port` in the firewall, so other devices on the network can
        reach it. Off: only the console itself, or a tunnel the host sets
        up (Tailscale, a VPN). FamiDrive never relays it.
      '';
    };
    https = mkOption {
      type = types.bool;
      default = true;
      description = ''
        Serve over HTTPS, with a certificate the console makes for itself
        on first start, so pairing tokens don't cross the network in the
        clear. A browser warns once about a certificate it doesn't know.
        Off: plain HTTP, for a host that puts its own HTTPS in front.
      '';
    };
  };

  config = lib.mkIf (cfg.enable && api.enable) {
    systemd.services.famidrive-api = {
      description = "FamiDrive's REST API and web client";
      wantedBy = [ "multi-user.target" ];
      after = [ "network.target" ];
      serviceConfig = {
        ExecStartPre = lib.mkIf api.https certificate;
        ExecStart = "${pkgs.famidrive-api}/bin/famidrive-api ${spec}";
        DynamicUser = true;
        # The toast daemons' shared sockets (overlays.nix): pairing codes
        # and what's on the TV.
        SupplementaryGroups = [ "famidrive" ];
        StateDirectory = "famidrive-api";
        StateDirectoryMode = "0700";
        Restart = "on-failure";
        ProtectSystem = "strict";
        ProtectHome = true;   # /home and /run/user too: never a player's files
        PrivateTmp = true;
        PrivateDevices = true;
        NoNewPrivileges = true;
        ProtectKernelTunables = true;
        ProtectKernelModules = true;
        ProtectControlGroups = true;
        RestrictAddressFamilies = [ "AF_UNIX" "AF_INET" "AF_INET6" ];
        RestrictNamespaces = true;
        LockPersonality = true;
        SystemCallArchitectures = "native";
      };
    };

    networking.firewall.allowedTCPPorts = lib.mkIf api.openFirewall [ api.port ];

    # Found by the web client's address on the network: <hostname>.local,
    # and as a FamiDrive service for a client that browses for one.
    services.avahi = lib.mkIf config.services.avahi.enable {
      extraServiceFiles.famidrive-api = ''
        <?xml version="1.0" standalone='no'?>
        <!DOCTYPE service-group SYSTEM "avahi-service.dtd">
        <service-group>
          <name replace-wildcards="yes">FamiDrive on %h</name>
          <service>
            <type>_famidrive._tcp</type>
            <port>${toString api.port}</port>
            <txt-record>api=/api/v1</txt-record>
            <txt-record>https=${lib.boolToString api.https}</txt-record>
          </service>
        </service-group>
      '';
    };
  };
}
