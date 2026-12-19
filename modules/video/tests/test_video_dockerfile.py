"""OPS-01: the Video image holds the shared libraries the module imports (storage adapter and key rules)."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DOCKERFILE = (REPO / "modules/video/Dockerfile").read_text(encoding="utf-8")


def test_the_image_copies_the_shared_storage_adapter_and_its_key_rules() -> None:
    assert "COPY libs/media_storage ./media_storage" in DOCKERFILE
    assert "COPY libs/media_paths ./media_paths" in DOCKERFILE
    assert "COPY libs/audit_log ./audit_log" in DOCKERFILE
    assert "COPY libs/gateway_session ./gateway_session" in DOCKERFILE
    assert "COPY libs/lti ./lti" in DOCKERFILE
    assert "COPY libs/page_server ./page_server" in DOCKERFILE


def test_the_libraries_are_copied_before_the_user_is_dropped() -> None:
    assert DOCKERFILE.index("COPY libs/media_storage") < DOCKERFILE.index(
        "USER learnops"
    )


def test_every_shared_library_the_module_imports_is_in_the_image() -> None:
    libraries = {
        p.name for p in (REPO / "libs").iterdir() if (p / "__init__.py").is_file()
    }
    imported = set()
    for source in (REPO / "modules/video/video").rglob("*.py"):
        for line in source.read_text(encoding="utf-8").splitlines():
            words = line.split()
            if len(words) > 1 and words[0] in ("from", "import"):
                imported.add(words[1].split(".")[0])
    assert imported & libraries
    for name in sorted(imported & libraries):
        assert f"COPY libs/{name} ./{name}" in DOCKERFILE, name


def test_the_pages_are_built_in_a_node_stage_from_the_lock_file_without_install_scripts() -> (
    None
):
    assert "FROM node:22-slim AS pages" in DOCKERFILE
    assert "npm ci --ignore-scripts" in DOCKERFILE
    assert "COPY --from=pages /pages/dist /srv/video-pages" in DOCKERFILE
    assert "VIDEO_STATIC_DIR=/srv/video-pages" in DOCKERFILE


def test_the_python_stages_use_the_bookworm_base_whose_openssl_the_lab_network_accepts() -> (
    None
):
    """On the lab network a TLS handshake from OpenSSL 3.5 (the unpinned `python:3.12-slim`) timed out, so
    `pip` and the ffmpeg download failed; the Bookworm image (OpenSSL 3.0) worked (17 Dec 2026)."""
    froms = [line for line in DOCKERFILE.splitlines() if line.startswith("FROM python")]
    assert froms == [
        "FROM python:3.12-slim-bookworm AS ffmpeg",
        "FROM python:3.12-slim-bookworm",
    ]


def final_stage() -> str:
    return DOCKERFILE.split("\nFROM ")[-1]  # the last stage is the image that runs


def test_node_is_not_in_the_final_image() -> None:
    final = final_stage()
    assert "node" not in final.lower().replace("node_modules", "")


def test_dockerignore_keeps_host_node_modules_and_builds_out_of_the_image_context() -> (
    None
):
    """If someone has run `npm ci` on their machine, `COPY modules/video/frontend ./` must not bring those
    host files (other platform's binaries) over the ones installed in the Node stage."""
    lines = {
        line.strip()
        for line in (REPO / ".dockerignore").read_text(encoding="utf-8").splitlines()
    }
    assert "**/node_modules" in lines
    assert "**/dist" in lines


# FR-V-03, decision 0026: the LGPL ffmpeg build is in the image, pinned and checked.
PINNED_URL = (
    "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-11-30-12-45/"
    "ffmpeg-n8.1.3-1018-g945159fc5b-linux64-lgpl-8.1.tar.xz"
)
PINNED_SHA256 = "254dbd9798cfd2248168239121a3385f06c6d41919051ebe11a5317c2ac2af5e"


def test_ffmpeg_is_the_pinned_lgpl_build_with_its_hash() -> None:
    assert f"ARG FFMPEG_URL={PINNED_URL}" in DOCKERFILE
    assert f"ARG FFMPEG_SHA256={PINNED_SHA256}" in DOCKERFILE
    assert "linux64-lgpl" in PINNED_URL and "gpl-" not in PINNED_URL.replace("lgpl", "")
    assert "latest" not in PINNED_URL  # never the rolling build (decision 0026)


def test_ffmpeg_comes_from_its_own_stage_through_the_checking_script() -> None:
    assert "AS ffmpeg" in DOCKERFILE
    assert "COPY modules/video/docker/fetch_ffmpeg.py" in DOCKERFILE
    assert "python /fetch_ffmpeg.py" in DOCKERFILE
    final = final_stage()
    assert (
        "COPY --from=ffmpeg /out/bin/ffmpeg /out/bin/ffprobe /usr/local/bin/" in final
    )
    assert (
        "/usr/share/doc/video-ffmpeg/LICENSE.txt" in final
    )  # the LGPL text travels with the program
    assert (
        "apt-get" not in DOCKERFILE
    )  # no distribution ffmpeg (a GPL build), no system packages


def test_the_image_points_the_pipeline_at_the_build_and_its_h264_encoder() -> None:
    final = final_stage()
    assert "FFMPEG_PATH=/usr/local/bin/ffmpeg" in final
    assert "FFPROBE_PATH=/usr/local/bin/ffprobe" in final
    assert "FFMPEG_H264_ENCODER=libopenh264" in final
    assert "libx264" not in DOCKERFILE  # GPL (decision 0013 is the demo only)


def test_ffmpeg_is_added_before_the_user_is_dropped() -> None:
    assert DOCKERFILE.index("COPY --from=ffmpeg") < DOCKERFILE.index("USER learnops")
