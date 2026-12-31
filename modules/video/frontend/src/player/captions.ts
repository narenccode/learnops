// Captions are the browser's own <track> elements on the video with the sound (FR-X-08).
import type { PlayerCaption } from "../types";

/** A track from another address loads only if the video asks with CORS; the media server must then
 * allow this page's address, as it already must for the Moodle snippet. */
export function needsCors(captions: PlayerCaption[]): boolean {
  return captions.some(
    (c) => new URL(c.url, window.location.href).origin !== window.location.origin,
  );
}

export function showCaptions(video: HTMLVideoElement | null | undefined, lang: string): void {
  for (const track of Array.from(video?.textTracks ?? []))
    track.mode = track.language === lang ? "showing" : "disabled";
}

export function languageName(lang: string): string {
  try {
    return new Intl.DisplayNames(["en"], { type: "language" }).of(lang) ?? lang;
  } catch {
    return lang; // not a language code the browser knows
  }
}
