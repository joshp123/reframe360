# reframe360, built from this checkout, with the ffmpeg it runs.
{ lib, stdenv, callPackage, clang, ffmpeg-headless, gitMinimal, cacert, makeWrapper, runCommand }:
let
  blood = callPackage ./blood.nix { };
  # The packages package.lock names. Their hash changes with it.
  bloodPackages = runCommand "reframe360-blood-packages" {
    nativeBuildInputs = [ blood gitMinimal cacert ];
    outputHashMode = "recursive";
    outputHash = "sha256-Bq55W9f9+hPe/NAaWf7PPpTQAoV0EnJiJYW7U+mgTSk=";
    BLOOD_TOOLCHAIN = "local";
  } ''
    export HOME=$TMPDIR BLOOD_PKG_CACHE=$out
    mkdir $out checkout && cd checkout
    cp ${../package.blood} package.blood && cp ${../package.lock} package.lock
    blood pkg fetch
    rm -rf $out/git; cd $out
    for e in $(ls -A); do echo "$(find $e -type f -exec sha256sum {} + | sort -k2 | sha256sum | cut -c1-10) $(find $e -printf '%y%m\n' | sort | uniq -c | tr -s '\n ' ' ') $e"; done
    exit 1
  '';
in
stdenv.mkDerivation {
  pname = "reframe360";
  version = lib.head (builtins.match ''.*version: "([^"]+)".*'' (builtins.readFile ../package.blood));
  src = lib.fileset.toSource {
    root = ../.;
    fileset = lib.fileset.unions [ ../src ../package.blood ../package.lock ];
  };
  nativeBuildInputs = [ blood clang makeWrapper ];
  env = {
    BLOOD_TOOLCHAIN = "local";
    BLOOD_OFFLINE = "1";
    BLOOD_CC = "clang";
  } // lib.optionalAttrs stdenv.hostPlatform.isLinux { BLOOD_CPU = "generic"; };
  buildPhase = ''
    # Blood only trusts a package cache of its own.
    cp -R ${bloodPackages} $TMPDIR/packages && chmod -R u+w $TMPDIR/packages
    export HOME=$TMPDIR BLOOD_PKG_CACHE=$TMPDIR/packages
    ${lib.optionalString stdenv.hostPlatform.isDarwin "export MACOSX_DEPLOYMENT_TARGET=14.4"}
    blood build --lto thin -o reframe360
  '';
  doCheck = true;
  checkPhase = "blood test";
  installPhase = ''
    install -D reframe360 $out/bin/reframe360
    wrapProgram $out/bin/reframe360 \
      --set-default FFMPEG ${lib.getExe' ffmpeg-headless "ffmpeg"} --set-default FFPROBE ${lib.getExe' ffmpeg-headless "ffprobe"}
  '';
  passthru = { inherit blood bloodPackages; };
  meta = {
    description = "Lets an AI agent edit Insta360 360° video without Insta360 Studio";
    homepage = "https://github.com/joshp123/reframe360";
    license = lib.licenses.mit;
    mainProgram = "reframe360";
    platforms = [ "aarch64-darwin" "x86_64-linux" "aarch64-linux" ];
  };
}
