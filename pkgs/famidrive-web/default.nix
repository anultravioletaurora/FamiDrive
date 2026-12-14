# The web client famidrive-api serves (#284): React, shadcn and TanStack
# Start in single-page mode, built to static files. To work on it, see
# vite.config.ts. bun installs and runs the scripts, as for the site;
# Vite itself runs on Node.
#
# nixpkgs has no builder for bun.lock, so node_modules is a fixed-output
# derivation that runs `bun install`. After changing bun.lock, set
# outputHash to lib.fakeHash, build, and copy the hash Nix prints.
#
# `bunx shadcn add` (4.24.1) imports cn from a package called "cn" and
# installs it, instead of the project's own src/lib/utils.ts: point the
# new component's import back at "@/lib/utils" and `bun remove cn`.
{ lib, stdenvNoCC, bun, nodejs_24 }:

let
  src = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.unions [
      ./package.json
      ./bun.lock
      ./tsconfig.json
      ./vite.config.ts
      ./components.json
      ./src
    ];
  };

  # Only the lockfile and manifest, so editing src doesn't refetch.
  node_modules = stdenvNoCC.mkDerivation {
    pname = "famidrive-web-node_modules";
    version = "0.1.0";
    src = lib.fileset.toSource {
      root = ./.;
      fileset = lib.fileset.unions [ ./package.json ./bun.lock ];
    };
    nativeBuildInputs = [ bun ];
    impureEnvVars = lib.fetchers.proxyImpureEnvVars;
    dontConfigure = true;
    # The consoles are x86_64-linux; --os/--cpu pin the optional native
    # packages (rolldown, lightningcss, tailwind's oxide) so the hash
    # doesn't depend on the machine that builds it. Hoisted, so the tree
    # has no .bun store of symlinks.
    buildPhase = ''
      runHook preBuild
      export HOME=$TMPDIR
      bun install --frozen-lockfile --ignore-scripts --no-progress \
        --linker=hoisted --os=linux --cpu=x64
      runHook postBuild
    '';
    installPhase = ''
      runHook preInstall
      cp -r node_modules $out
      runHook postInstall
    '';
    dontFixup = true;
    outputHash = "sha256-ZdMGzrQa2Ik68vqKLPEnouSujfWY1smwEFaVch/42Ug=";
    outputHashAlgo = "sha256";
    outputHashMode = "recursive";
  };
in
stdenvNoCC.mkDerivation {
  pname = "famidrive-web";
  version = "0.1.0";
  inherit src;
  nativeBuildInputs = [ bun nodejs_24 ];
  passthru = { inherit node_modules; };
  # Type-check too: a mistake fails the build, not a phone. After the
  # build, which generates src/routeTree.gen.ts.
  buildPhase = ''
    runHook preBuild
    export HOME=$TMPDIR
    cp -r ${node_modules} node_modules
    chmod -R u+w node_modules
    patchShebangs node_modules
    bun run build
    bun run check
    runHook postBuild
  '';
  installPhase = ''
    runHook preInstall
    cp -r dist/client $out
    runHook postInstall
  '';
}
