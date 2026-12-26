# What this project is built and tested with.
{ config, pkgs, ... }:
let
  blood = pkgs.callPackage ./nix/blood.nix { };
in
{
  packages = [ blood pkgs.ffmpeg ] ++ pkgs.lib.optionals pkgs.stdenv.hostPlatform.isLinux [ pkgs.clang ];
  env = {
    BLOOD_TOOLCHAIN = "local";
    REFRAME360_COMPLAINTS = "${config.devenv.root}/complaints.md";
  } // pkgs.lib.optionalAttrs pkgs.stdenv.hostPlatform.isDarwin { BLOOD_CC = "/usr/bin/clang"; };

  # Always the code in this checkout. When nothing has changed, building takes half a second.
  scripts.reframe360.exec = ''
    built=$(cd "$DEVENV_ROOT" && { blood pkg fetch --offline || blood pkg fetch; } 2>&1 && blood build --lto thin -o "$DEVENV_STATE/reframe360" 2>&1) || { echo "$built" >&2; exit 1; }
    if [ "$(uname -s)" = "Darwin" ] && command -v swiftc >/dev/null 2>&1 && [ -f "$DEVENV_ROOT/helpers/reframe360-vfi.swift" ]; then
      if [ ! -x "$DEVENV_STATE/reframe360-vfi" ] || [ "$DEVENV_ROOT/helpers/reframe360-vfi.swift" -nt "$DEVENV_STATE/reframe360-vfi" ]; then
        swiftc -O -parse-as-library "$DEVENV_ROOT/helpers/reframe360-vfi.swift" -o "$DEVENV_STATE/reframe360-vfi" 2>/dev/null || true
      fi
    fi
    exec "$DEVENV_STATE/reframe360" "$@"
  '';
}
