#!/usr/bin/env bash
# Build the two standalone Windows executables and keep their exact sources together.
# Ubuntu 24.04 with gcc-mingw-w64-x86-64-win32, nasm, make, pkg-config and curl.
set -euo pipefail

src=$PWD
out=$PWD/windows-media
mkdir -p "$out"
if [[ ! -f ffmpeg-9.1.tar.xz ]]; then
    curl -fsSL --retry 3 https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz -o ffmpeg-9.1.tar.xz
fi
if [[ ! -f x264.tar.gz ]]; then
    curl -fsSL --retry 3 https://codeload.github.com/mirror/x264/tar.gz/31e19f92f00c7003fa115047ce50978bc98c3a0d -o x264.tar.gz
fi
if [[ ! -f nv-codec-headers.tar.gz ]]; then
    curl -fsSL --retry 3 https://codeload.github.com/FFmpeg/nv-codec-headers/tar.gz/refs/tags/n13.0.19.0 -o nv-codec-headers.tar.gz
fi
sha256sum --check <<'HASHES'
1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433  ffmpeg-9.1.tar.xz
d053c9d86988d6bc78237ca5205865c5ddf99c98ef4cd9927eec8f6d388f6dd9  x264.tar.gz
86d15d1a7c0ac73a0eafdfc57bebfeba7da8264595bf531cf4d8db1c22940116  nv-codec-headers.tar.gz
HASHES

mkdir x264 nv-codec-headers
tar -xzf nv-codec-headers.tar.gz --strip-components=1 -C nv-codec-headers
make -C nv-codec-headers PREFIX="$src/local" install
tar -xzf x264.tar.gz --strip-components=1 -C x264
tar -xf ffmpeg-9.1.tar.xz
cd x264
./configure --host=x86_64-w64-mingw32 --cross-prefix=x86_64-w64-mingw32- \
    --prefix="$src/local" --enable-static --disable-cli --disable-opencl --bit-depth=8
make -j"$(nproc)" install

cd ../ffmpeg-9.1
export PKG_CONFIG_LIBDIR="$src/local/lib/pkgconfig"
./configure --arch=x86_64 --target-os=mingw32 --cross-prefix=x86_64-w64-mingw32- \
    --enable-ffnvcodec --enable-nvdec \
    --pkg-config=pkg-config --pkg-config-flags=--static --extra-ldflags=-static \
    --disable-autodetect --enable-gpl --enable-libx264 --disable-doc --disable-debug \
    --disable-network --disable-ffplay --disable-encoders --enable-encoder=libx264,prores_ks,aac,pcm_s16le,rawvideo,mjpeg
make -j"$(nproc)" ffmpeg.exe ffprobe.exe
grep -qx '#define CONFIG_HEVC_NVDEC_HWACCEL 1' config_components.h
cp ffmpeg.exe ffprobe.exe "$out"
cp COPYING.GPLv2 "$out/FFmpeg-COPYING.txt"
cp ../x264/COPYING "$out/x264-COPYING.txt"
for header in ../nv-codec-headers/include/ffnvcodec/*.h; do
    echo "${header##*/}"
    sed -n '1,/^ \*\//p' "$header"
done > "$out/nv-codec-headers-COPYING.txt"
