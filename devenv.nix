# What this project is built and tested with.
{ pkgs, ... }:
let
  version = "0.0.22"; # the same as `toolchain` in package.blood
  archive =
    {
      aarch64-darwin = { platform = "macos-arm64"; sha256 = "c25990eff1787df0a1be04a66173f5f46c32d0c9c90766ec3b28a70d6f17d5c4"; };
      x86_64-linux = { platform = "linux-x86_64"; sha256 = "f2189452575967f00d754e8a9c67dc6a915f9d8e8110b65514dcf52547e20b7b"; };
      aarch64-linux = { platform = "linux-arm64"; sha256 = "2a40114ff137097ea3910351f8859762712af567d5d4387ccf92ed15071da468"; };
    }
    .${pkgs.stdenv.hostPlatform.system};
  blood = pkgs.runCommandLocal "blood-${version}" {
    src = pkgs.fetchurl {
      url = "https://github.com/anomalyco/blood/releases/download/v${version}/blood-${version}-${archive.platform}.tar.gz";
      inherit (archive) sha256;
    };
    dontFixup = true;
  } ''
    mkdir -p $out/toolchain $out/bin
    tar -xzf $src -C $out/toolchain
    ln -s $out/toolchain/blood $out/bin/blood
  '';
in
{
  packages = [ blood pkgs.ffmpeg ] ++ pkgs.lib.optionals pkgs.stdenv.hostPlatform.isLinux [ pkgs.clang ];
  env = {
    BLOOD_TOOLCHAIN = "local";
  } // pkgs.lib.optionalAttrs pkgs.stdenv.hostPlatform.isDarwin { BLOOD_CC = "/usr/bin/clang"; };
}
