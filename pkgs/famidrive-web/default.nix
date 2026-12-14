# The web client famidrive-api serves (#284): React, shadcn and TanStack
# Start in single-page mode, built to static files. To work on it, see
# vite.config.ts; after changing package-lock.json, update npmDepsHash
# (nix run nixpkgs#prefetch-npm-deps package-lock.json).
#
# `npx shadcn add` (4.24.1) imports cn from a package called "cn" and
# installs it, instead of the project's own src/lib/utils.ts: point the
# new component's import back at "@/lib/utils" and `npm uninstall cn`.
{ lib, buildNpmPackage, nodejs_24 }:

buildNpmPackage {
  pname = "famidrive-web";
  version = "0.1.0";
  src = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.unions [
      ./package.json
      ./package-lock.json
      ./tsconfig.json
      ./vite.config.ts
      ./components.json
      ./src
    ];
  };
  nodejs = nodejs_24;
  npmDepsHash = "sha256-Mk3FDDwW4HGLFrBk2sTvwEUssDddXpAHyJhvTls3fRw=";
  # Type-check first: a mistake fails the build, not a phone.
  buildPhase = ''
    runHook preBuild
    npx vite build
    npx tsc --noEmit
    runHook postBuild
  '';
  installPhase = ''
    runHook preInstall
    cp -r dist/client $out
    runHook postInstall
  '';
}
