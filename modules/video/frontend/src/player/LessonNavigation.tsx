// Moving through the lecture by slide (FR-X-06) and by chapter (FR-X-07). Titles and slide text are
// shown as plain text.
import { useState, type KeyboardEvent } from "react";

import { time as clock } from "../pages/Chapters";
import { fill, strings } from "../strings";
import type { PlayerChapter, PlayerSlide } from "../types";

interface Props {
  now: number;
  seek: (seconds: number) => void;
}

/** The last item that has started; -1 before the first. The items are in time order. */
function present(starts: number[], now: number): number {
  return starts.filter((start) => start <= now).length - 1;
}

// Left and right move between thumbnails; Enter and Space press them, as for any button.
function arrows(event: KeyboardEvent<HTMLButtonElement>): void {
  const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
  const item = event.currentTarget.parentElement;
  const next = step === 1 ? item?.nextElementSibling : item?.previousElementSibling;
  if (step === 0 || !next) return;
  event.preventDefault();
  next.querySelector("button")?.focus();
}

export function SlideStrip({ slides, now, seek }: Props & { slides: PlayerSlide[] }) {
  const [open, setOpen] = useState(true);
  if (slides.length === 0) return null;
  const at = present(
    slides.map((s) => s.t),
    now,
  );
  return (
    <>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? strings.playerHideSlides : strings.playerShowSlides}
      </button>
      {open && (
        <ul className="player-slides" aria-label={strings.playerSlides}>
          {slides.map((s, i) => (
            <li key={s.url}>
              <button
                type="button"
                aria-current={i === at ? "true" : undefined}
                onClick={() => seek(s.t)}
                onKeyDown={arrows}
              >
                <img
                  src={s.url}
                  alt={s.text || fill(strings.playerSlideAt, { time: clock(s.t) })}
                  loading="lazy"
                />
              </button>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export function ChapterList({ chapters, now, seek }: Props & { chapters: PlayerChapter[] }) {
  if (chapters.length === 0) return null;
  const at = present(
    chapters.map((c) => c.start),
    now,
  );
  return (
    <ol className="player-chapters" aria-label={strings.playerChapters}>
      {chapters.map((c, i) => (
        <li key={c.start}>
          <button
            type="button"
            aria-current={i === at ? "true" : undefined}
            onClick={() => seek(c.start)}
          >
            {clock(c.start)} {c.title}
          </button>
        </li>
      ))}
    </ol>
  );
}
