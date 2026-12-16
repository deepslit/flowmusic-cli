#!/usr/bin/env bash
# Build a standalone audio-only FFmpeg. Run from the checkout, in UCRT64 on Windows.
set -euo pipefail
root="$PWD"
dest="$root/dist/tools"
mkdir -p "$dest"
version=8.1.4
src="ffmpeg-$version.tar.xz"
digest=8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac
cd "$dest"
if [[ ! -f "$src" ]]; then
  curl --proto '=https' --proto-redir '=https' --retry 4 --max-time 180 -fsSL "https://ffmpeg.org/releases/$src" -o "$src"
fi
if command -v sha256sum >/dev/null; then
  echo "$digest  $src" | sha256sum -c -
else
  echo "$digest  $src" | shasum -a 256 -c -
fi
tmp=$(mktemp -d)
tar -xf "$src" -C "$tmp"
cd "$tmp/ffmpeg-$version"
cp COPYING.LGPLv2.1 LICENSE.md "$dest/"
cp "$root/scripts/ci/build_ffmpeg.sh" "$dest/"
exe=ffmpeg
args=(--enable-static)
if [[ "${MSYSTEM:-}" == UCRT64 ]]; then
  exe=ffmpeg.exe
  args+=(--extra-ldflags=-static)
  gcc -municode -static -Os -s -Wall -Werror "$root/scripts/ci/windows.c" -o "$dest/flowmusic.exe"
fi
./configure --disable-autodetect --disable-network --disable-doc --disable-debug \
  --disable-asm --disable-ffplay --disable-ffprobe --disable-everything --enable-ffmpeg \
  --disable-avdevice --disable-swscale --enable-protocol=file,pipe \
  --enable-demuxer=wav,mp3,mov,ogg,flac,aac --enable-muxer=wav,ipod,mp4,null,pcm_s16le \
  --enable-decoder='pcm_*,mp3,mp3float,aac,aac_fixed,alac,flac,vorbis,opus' \
  --enable-encoder=pcm_s16le,aac --enable-parser=aac,mpegaudio,flac,opus,vorbis \
  --enable-filter=aresample,aformat,atrim,asetpts,volume,afade,adelay,apad,amix,asplit,sidechaincompress,alimiter,loudnorm,volumedetect,anull,anullsrc,sine \
  "${args[@]}" >configure.log || { tail -60 configure.log; exit 1; }
make -s -j 4 "$exe" >build.log || { tail -40 build.log; exit 1; }
cp "$exe" "$dest/"
"$dest/$exe" -version
"$dest/$exe" -hide_banner -L 2>&1 | grep -i "Lesser General"
