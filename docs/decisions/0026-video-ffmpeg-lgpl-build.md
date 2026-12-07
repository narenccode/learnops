# 0026. Video pipeline: the proposed ffmpeg build (LGPL)

**Date:** 2026-12-07
**Status:** **Proposed** by Student 4 (Video). Not approved. The guide approves the licence.
**Number:** 0026, the next free number when this was written (`main` has up to 0024; open PR #308 uses 0025). Taken again
at merge if another record merges first.
**Requirements:** PRD C-11 (licences), FR-V-03, FR-V-04, FR-V-07; Video design Q10
**Contracts touched:** none.

## Context

The pipeline starts `ffmpeg` and `ffprobe` as separate programs and never links them (design Q10). Q10 asks for an LGPL
build without GPL-only parts that can still produce H.264 and AAC. Decision 0013 allows GPL `libx264` for the demo only.
On 7 December 2026 the guide answered on issue #112: only an LGPL build, because Ubuntu's own package is a GPL build;
record the proposed build and its `-version` output in a decision record.

## Proposal

Use the **`linux64-lgpl`** (static) build of [BtbN/FFmpeg-Builds](https://github.com/BtbN/FFmpeg-Builds), from a release
branch (8.1 chosen, not the development branch), unmodified, run as a separate program.

- **Pinned download:** release
  [`autobuild-2026-11-30-12-45`](https://github.com/BtbN/FFmpeg-Builds/releases/tag/autobuild-2026-11-30-12-45), file
  `ffmpeg-n8.1.3-1018-g945159fc5b-linux64-lgpl-8.1.tar.xz`, 56,481,012 bytes, SHA-256
  `254dbd9798cfd2248168239121a3385f06c6d41919051ebe11a5317c2ac2af5e`. Never the rolling `latest`. It is the last build
  of November; the project's README says such builds are kept for two years, daily ones only 14 days. A copy of the file
  should still be kept, because the project can change that.
- **H.264:** `libopenh264`. **AAC:** FFmpeg's own `aac` encoder.
- **Configuration:** `FFMPEG_PATH`, `FFPROBE_PATH` and `FFMPEG_H264_ENCODER=libopenh264` (the last is read by the
  transcode step in draft PR #309).

## What was checked, and how

Read on 7 December 2026. Build scripts at BtbN/FFmpeg-Builds commit `451e14d`.

| Point | Finding | Source |
|---|---|---|
| Licence of the variant | Configured with `--enable-version3`; licence file `COPYING.LGPLv3` | `variants/defaults-lgpl.sh` |
| OpenH264 | Enabled; compiled from Cisco's source and linked statically | `scripts.d/50-openh264.sh` |
| `libx264` (GPL) | Disabled for `lgpl` variants | `scripts.d/50-x264.sh` |
| `fdk-aac` (non-free) | Enabled for `nonfree` variants only | `scripts.d/50-fdk-aac.sh` |
| LGPL conditions | Build without `--enable-gpl` and `--enable-nonfree`; no GPL libraries | [ffmpeg.org/legal.html](https://ffmpeg.org/legal.html) (not legal advice) |
| Native AAC encoder | Part of FFmpeg; no external library | [ffmpeg.org/ffmpeg-codecs.html](https://ffmpeg.org/ffmpeg-codecs.html) |
| Software H.264 encoders | Only x264 (GPL) and OpenH264 are named | [ffmpeg.org/general.html](https://ffmpeg.org/general.html) |

## For the guide to decide: H.264 patents

- OpenH264's source is under the two-clause BSD licence ([FAQ](https://www.openh264.org/faq.html)).
- Cisco pays patent licence fees only for **its own binary**. Whoever uses the source is responsible for any fees, and
  this build compiles the source.
- Cisco's [binary licence](https://www.openh264.org/BINARY_LICENSE.txt) is written for a binary downloaded separately to
  an end user's device, which does not obviously fit a server.
- Student 4 is not able to say whether this is acceptable for the project. It is a patent question, separate from the
  LGPL copyright licence.

Choices, as far as Student 4 can see them:

1. Accept this build for the lab and test data, with the patent point recorded.
2. Ask for something else first: a build that uses Cisco's binary, a hardware encoder if the host has one (not checked),
   another narrow exception, or a PRD change of codec.

## Cost and limits

- Picture quality and speed of OpenH264 are **not measured**. FR-V-03 and G-7 (90 minutes ready in 30) must be checked on
  the host.
- The transcode command in #309 sets no video bitrate; it will need one, chosen from a test on this build.
- The other libraries inside the static build have **not** had their licences checked.

## Run on 7 December 2026

On a Windows laptop, in a throwaway Docker container (`python:3.12-slim`, no network, unprivileged user), after the
SHA-256 matched. Nothing was installed.

`ffmpeg -version`:

```text
ffmpeg version n8.1.3-1018-g945159fc5b-20261130 Copyright (c) 2000-2026 the FFmpeg developers
built with gcc 16.2.0 (crosstool-NG 1.29.0.36_fbb6372)
configuration: --prefix=/ffbuild/prefix --pkg-config-flags=--static --pkg-config=pkg-config --cross-prefix=x86_64-ffbuild-linux-gnu- --arch=x86_64 --target-os=linux --enable-version3 --disable-debug --enable-iconv --enable-zlib --enable-libxml2 --enable-libsoxr --enable-openssl --enable-libvmaf --enable-fontconfig --enable-libharfbuzz --enable-libfreetype --enable-libfribidi --enable-lcms2 --enable-vulkan --enable-libshaderc --enable-libdav1d --enable-libvorbis --enable-librav1e --enable-librsvg --enable-libxcb --enable-xlib --enable-libpulse --enable-gmp --enable-lzma --enable-liblcevc-dec --enable-opencl --enable-amf --enable-libaom --disable-avisynth --enable-chromaprint --disable-libdavs2 --disable-libdvdread --disable-libdvdnav --disable-libfdk-aac --enable-ffnvcodec --enable-cuda-llvm --disable-frei0r --enable-libgme --enable-libkvazaar --enable-libaribb24 --enable-libaribcaption --enable-libass --enable-libbluray --enable-libjxl --enable-libmp3lame --enable-libopus --enable-libplacebo --enable-librist --enable-libssh --enable-libtheora --enable-libvpx --enable-libwebp --enable-libzmq --enable-lv2 --enable-libvpl --enable-openal --enable-liboapv --enable-libopencore-amrnb --enable-libopencore-amrwb --enable-libopenh264 --enable-libopenjpeg --enable-libopenmpt --disable-librubberband --disable-schannel --enable-sdl2 --enable-libsnappy --enable-libsrt --enable-libsvtav1 --enable-libtwolame --enable-libuavs3d --enable-libdrm --enable-vaapi --enable-vapoursynth --disable-libvidstab --enable-libvvenc --disable-whisper --disable-libx264 --disable-libx265 --disable-libxavs2 --disable-libxvid --enable-libzimg --disable-libzvbi --extra-cflags=-DLIBTWOLAME_STATIC --extra-cxxflags= --extra-libs='-lgomp -ldl' --extra-ldflags=-pthread --extra-ldexeflags= --cc=x86_64-ffbuild-linux-gnu-gcc --cxx=x86_64-ffbuild-linux-gnu-g++ --ar=x86_64-ffbuild-linux-gnu-gcc-ar --ranlib=x86_64-ffbuild-linux-gnu-gcc-ranlib --nm=x86_64-ffbuild-linux-gnu-gcc-nm --extra-version=20261130
libavutil      60. 26.104 / 60. 26.104
libavcodec     62. 28.104 / 62. 28.104
libavformat    62. 12.104 / 62. 12.104
libavdevice    62.  3.104 / 62.  3.104
libavfilter    11. 14.104 / 11. 14.104
libswscale      9.  5.104 /  9.  5.104
libswresample   6.  3.104 /  6.  3.104
```

`ffmpeg -encoders`, the two this pipeline needs:

```text
 V....D libopenh264          OpenH264 H.264 / AVC / MPEG-4 AVC / MPEG-4 part 10 (codec h264)
 A....D aac                  AAC (Advanced Audio Coding)
```

- The configuration line has `--enable-version3`, `--disable-libx264`, `--disable-libx265` and `--disable-libfdk-aac`,
  and neither `--enable-gpl` nor `--enable-nonfree`. `ffmpeg -L` prints the GNU Lesser General Public License,
  version 3 or later.
- Trial on a 5-second generated test pattern and tone: wrote H.264 (**Constrained Baseline** profile, 1280x720, 2500
  kbit/s asked) with AAC-LC, a JPEG still and 16 kHz mono PCM audio. The `scdet`, `select` and `scale` filters are
  present.

## Not verified

- Not run on the tools host, which does not exist yet.
- Only a synthetic 5-second clip was encoded. Picture quality, speed, playback in browsers and a real lecture
  (FR-V-03, G-7) are not tested.
- The OpenH264 encoder options in FFmpeg's documentation were read only as a summary.
