// Full screen for one pane (FR-X-10). The browser's own way out (Esc, or the back gesture) is used.
import { fill, strings } from "../strings";
import type { PlayerTrack } from "../types";

// iPhones offer full screen on a video only through these older names, to enter and to leave it.
type Video = HTMLVideoElement & {
  webkitDisplayingFullscreen?: boolean;
  webkitEnterFullscreen?: () => void;
  webkitExitFullscreen?: () => void;
};

function enlarge(video: Video | null | undefined): void {
  if (!video) return;
  if (typeof video.requestFullscreen === "function") {
    // A refusal leaves the page as it is, which needs no message.
    void video.requestFullscreen().catch(() => undefined);
  } else video.webkitEnterFullscreen?.();
}

/** A question drawn over the page cannot be seen while a video fills the screen. */
export function leaveFullScreen(): void {
  if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
  // The iPhone's own player does not show up in `fullscreenElement`.
  document.querySelectorAll<Video>("video").forEach((video) => {
    if (video.webkitDisplayingFullscreen) video.webkitExitFullscreen?.();
  });
}

interface Props {
  roles: PlayerTrack["role"][];
  video: (role: PlayerTrack["role"]) => HTMLVideoElement | null | undefined;
}

export function FullScreen({ roles, video }: Props) {
  return roles.map((role) => (
    <button key={role} type="button" onClick={() => enlarge(video(role))}>
      {fill(strings.playerFullScreen, { pane: strings.playerTracks[role] })}
    </button>
  ));
}
