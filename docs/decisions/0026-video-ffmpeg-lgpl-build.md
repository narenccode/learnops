# 0026. Video pipeline: the ffmpeg build (LGPL)

**Date:** 2026-12-07
**Status:** **Accepted** by the guide on 8 December 2026, **for the lab and the test data only**
([his conditions](https://github.com/narenccode/learnops/issues/112#issuecomment-7507248546); [his confirmation](https://github.com/narenccode/learnops/issues/112#issuecomment-7520074149), item 2, after the additions asked there were made).
Proposed by Student 4 (Video). The H.264 patent point stays open: before the tool serves real learners the guide decides
again between Cisco's binary, another encoder, or accepting the risk.
**Number:** 0026 (merged with #329; 0025 is in open pull request #308).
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

- **Pinned download:** release `autobuild-2026-11-30-12-45`, file
  `ffmpeg-n8.1.3-1018-g945159fc5b-linux64-lgpl-8.1.tar.xz`, 56,481,012 bytes, from
  <https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-11-30-12-45/ffmpeg-n8.1.3-1018-g945159fc5b-linux64-lgpl-8.1.tar.xz>
- **SHA-256:** `254dbd9798cfd2248168239121a3385f06c6d41919051ebe11a5317c2ac2af5e`. The hash computed on the
  downloaded file (`sha256sum -c`) matched the digest GitHub's API shows for this file.
- The project was `BtbN/FFmpeg-Builds`; on 8 December 2026 GitHub answers for it as `FFmpeg-Builds/FFmpeg-Builds`.
- Never the rolling `latest`. It is the last build of November; the project's README says such builds are kept for two years, daily ones only 14 days. A copy of the file
  should still be kept, because the project can change that.
- **H.264:** `libopenh264`. **AAC:** FFmpeg's own `aac` encoder.
- **Configuration:** `FFMPEG_PATH`, `FFPROBE_PATH` and `FFMPEG_H264_ENCODER=libopenh264` (the last is read by the
  transcode step in draft PR #309).

## What was checked, and how

Read on 7 December 2026, and again on 8 December at the commit the release tag points to,
`c749f2e6531ef8ff4b83c5babe7af739d5243aa6`. An earlier version of this record named `451e14d`; that commit is three
commits later and is dated after the release was published, so it was not the right one. The four script findings
below hold at `c749f2e`.

| Point | Finding | Source |
|---|---|---|
| Licence of the variant | Configured with `--enable-version3`; licence file `COPYING.LGPLv3` | `variants/defaults-lgpl.sh` |
| OpenH264 | Enabled; compiled from Cisco's source and linked statically | `scripts.d/50-openh264.sh` |
| `libx264` (GPL) | Disabled for `lgpl` variants | `scripts.d/50-x264.sh` |
| `fdk-aac` (non-free) | Enabled for `nonfree` variants only | `scripts.d/50-fdk-aac.sh` |
| LGPL conditions | Build without `--enable-gpl` and `--enable-nonfree`; no GPL libraries | [ffmpeg.org/legal.html](https://ffmpeg.org/legal.html) (not legal advice) |
| Native AAC encoder | Part of FFmpeg; no external library | [ffmpeg.org/ffmpeg-codecs.html](https://ffmpeg.org/ffmpeg-codecs.html) |
| Software H.264 encoders | Only x264 (GPL) and OpenH264 are named | [ffmpeg.org/general.html](https://ffmpeg.org/general.html) |

## Where the source is

- FFmpeg:
  [`945159fc5ba05803b630b64bfe62ace6d50b85ad`](https://github.com/FFmpeg/FFmpeg/commit/945159fc5ba05803b630b64bfe62ace6d50b85ad)
  (the `g945159fc5b` in the version).
- Build scripts:
  [`c749f2e`](https://github.com/FFmpeg-Builds/FFmpeg-Builds/tree/c749f2e6531ef8ff4b83c5babe7af739d5243aa6). The library
  scripts read for this record each name a source repository and commit; OpenH264 is
  `1bca62311e447fd9c39fc93de2c4b96cd5ce971c` of `cisco/openh264`.
- The release has no source archive, and these are other people's repositories. If the build is put into an image or a
  release handed to someone, the LGPL conditions (offer the source, and let them replace the library) apply to this
  project, and it needs its own copy of the source. That has not been done.

## Libraries whose licences were not checked

There are more than 45 external libraries in this static build (the configure line has 46 `--enable-lib` options, and
others without that prefix), for example `libsrt` (MPL-2.0). Their licences were **not** checked one by one. The reason
this is accepted, in the guide's own words rather than something this record shows: FFmpeg's `configure` only allows a
GPL or non-free library together with `--enable-gpl` or `--enable-nonfree`, and this build has neither.

## H.264 patents: open before real learners

- OpenH264's source is under the two-clause BSD licence ([FAQ](https://www.openh264.org/faq.html)).
- Cisco pays patent licence fees only for **its own binary**. Whoever uses the source is responsible for any fees, and
  this build compiles the source, so the fees could fall to the project.
- Cisco's [binary licence](https://www.openh264.org/BINARY_LICENSE.txt) is written for a binary downloaded separately to
  an end user's device, which does not obviously fit a server.
- **Guide, 8 December 2026:** accepted for the lab and the test data. **Not decided for real learners.**
- **Open:** before the tool serves real learners, the guide decides again between Cisco's binary, another encoder, or
  accepting the risk.
- Decision 0013 (`libx264` for the demo) stays a separate, narrow exception and is not a precedent.

## The guide's licence reading

PRD C-11 allows LGPL and MPL-2.0 only as an unmodified library and does not say whether a program run as a separate
process counts. For this unmodified build, run as a separate program and never linked (design Q10), the guide reads it
as allowed. That reading is for this build only.

## Cost and limits

- Picture quality and speed of OpenH264 are **not verified**. FR-V-03 and G-7 (90 minutes ready in 30) must be checked on
  the host.
- The transcode command in #309 sets no video bitrate; it will need one, chosen from a test on this build.

## Run on 7 and 8 December 2026

On a Windows laptop, in a throwaway Docker container (`python:3.12-slim`, no network, unprivileged user), after the
SHA-256 matched. Nothing was installed. **This is not the lab host's output**, which design section 8 asks for; the
host was not set up then. `-version` and `-encoders` were run on 7 December, `-L` and `-filters` on 8 December.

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
  and neither `--enable-gpl` nor `--enable-nonfree`.
- Trial on a 5-second generated test pattern and tone: wrote H.264 (**Constrained Baseline** profile, 1280x720, 2500
  kbit/s asked) with AAC-LC, a JPEG still and 16 kHz mono PCM audio.

`ffmpeg -L`:

```text
ffmpeg is free software; you can redistribute it and/or modify
it under the terms of the GNU Lesser General Public License as published by
the Free Software Foundation; either version 3 of the License, or
(at your option) any later version.

ffmpeg is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU Lesser General Public License for more details.

You should have received a copy of the GNU Lesser General Public License
along with ffmpeg.  If not, see <http://www.gnu.org/licenses/>.
```

`ffmpeg -filters`, the three filters named for this pipeline:

```text
 .. scale             V->V       Scale the input video size and/or convert the image format.
 .. scdet             V->V       Detect video scene change
 .. select            V->N       Select video frames to pass in output.
```

## Not verified

- Not run on the tools host: the host exists (Docker, nginx with HTTPS), but no student login is set up yet and this build has not been run there.
- The trial recorded above used only a synthetic 5-second clip. Five of the project's test lectures were also converted
  with this build on the same laptop on 8 December; nothing from that run is claimed here. Picture quality, speed,
  playback in browsers and a real lecture on the host (FR-V-03, G-7) are not verified.
- The OpenH264 encoder options in FFmpeg's documentation were read only as a summary.
