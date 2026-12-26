# The Blood compiler, as released: the version `toolchain` names in package.blood.
{ lib, stdenv, fetchurl, proot }:
let
  version = lib.head (builtins.match ''.*toolchain: "([^"]+)".*'' (builtins.readFile ../package.blood));
  archive =
    {
      aarch64-darwin = { platform = "macos-arm64"; sha256 = "092cfc0b1a1b47b59e237d0ccf419a0c39ccc57e2f88b348fea947490574fac7"; };
      x86_64-linux = { platform = "linux-x86_64"; sha256 = "e17a873659d8efbc8b772a50fdfda5d4caa34918f03d69b7bbc519028aceda94"; };
      aarch64-linux = { platform = "linux-arm64"; sha256 = "668b100fa33ad18a6ecd06977bf758c0c24eccdcdf2ea8f813d37d83c7f483d9"; };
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
