# The Blood compiler, as released: the version `toolchain` names in package.blood.
{ lib, stdenv, fetchurl, proot }:
let
  version = lib.head (builtins.match ''.*toolchain: "([^"]+)".*'' (builtins.readFile ../package.blood));
  archive =
    {
      aarch64-darwin = { platform = "macos-arm64"; sha256 = "f211878a859e2c230a952092a10b07979783afc18d68ab321f4ea927c3e34355"; };
      x86_64-linux = { platform = "linux-x86_64"; sha256 = "22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a"; };
      aarch64-linux = { platform = "linux-arm64"; sha256 = "d91624e00ac7560d213b17b6e0e44bd147710971a15a4fbd6985bf6efb506d7e"; };
    }
    .${stdenv.hostPlatform.system} or (throw "Blood has no compiler for ${stdenv.hostPlatform.system}");
  loader = { x86_64-linux = "/lib64/ld-linux-x86-64.so.2"; aarch64-linux = "/lib/ld-linux-aarch64.so.1"; }.${stdenv.hostPlatform.system};
in
stdenv.mkDerivation {
  pname = "blood";
  inherit version;
  src = fetchurl {
    url = "https://github.com/anomalyco/blood/releases/download/v${version}/blood-${version}-${archive.platform}.tar.gz";
    inherit (archive) sha256;
  };
  sourceRoot = ".";
  # The compiler only accepts its precompiled library while its own bytes are as released.
  dontFixup = true;
  installPhase = ''
    mkdir -p $out/toolchain $out/bin
    cp -R blood* share std-store *.md LICENSE UNICODE-LICENSE.txt $out/toolchain
  '' + (if stdenv.hostPlatform.isLinux then ''
    # So its loader has to be where other Linux systems keep it, which proot arranges without any privileges.
    cat > $out/bin/blood <<EOF
    #!${stdenv.shell}
    exec ${lib.getExe proot} -b ${stdenv.cc.bintools.dynamicLinker}:${loader} $out/toolchain/blood "\$@"
    EOF
    chmod +x $out/bin/blood
  '' else ''
    ln -s $out/toolchain/blood $out/bin/blood
  '');
}
