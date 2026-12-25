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
    exec "$DEVENV_STATE/reframe360" "$@"
  '';
}
