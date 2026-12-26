# reframe360, built from this checkout, with the ffmpeg it runs.
{ lib, stdenv, callPackage, clang, ffmpeg-headless, gitMinimal, cacert, makeWrapper, runCommand }:
let
  blood = callPackage ./blood.nix { };
  # The packages package.lock names, and Blood's receipts for them. Their hash changes with it, and with nothing
  # else: the compiler also leaves caches of its own beside them (ffi-symbols, on some machines).
  bloodPackages = runCommand "reframe360-blood-packages" {
    nativeBuildInputs = [ blood gitMinimal cacert ];
    outputHashMode = "recursive";
    outputHash = "sha256-UzUj4w7KgFf1wTgDZPGI7G+uS0q/uWbANFoI8NGw/bs=";
    BLOOD_TOOLCHAIN = "local";
  } ''
    export HOME=$TMPDIR BLOOD_PKG_CACHE=$TMPDIR/cache
    mkdir $out cache checkout && cd checkout
    cp ${../package.blood} package.blood && cp ${../package.lock} package.lock
    blood pkg fetch
    cd $BLOOD_PKG_CACHE
    cp -R .git-* .tag-* .ws-* $(grep -o 'blake3:[0-9a-f]*' ../checkout/package.lock | cut -d: -f2) $out
  '';
in
stdenv.mkDerivation {
  pname = "reframe360";
  version = lib.head (builtins.match ''.*version: "([^"]+)".*'' (builtins.readFile ../package.blood));
  src = lib.fileset.toSource {
    root = ../.;
    fileset = lib.fileset.unions [ ../src ../helpers ../package.blood ../package.lock ];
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
    install -D helpers/reframe360-track-edgetam.py $out/share/reframe360/reframe360-track-edgetam.py
    install -D helpers/reframe360-vfi.swift $out/share/reframe360/reframe360-vfi.swift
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
