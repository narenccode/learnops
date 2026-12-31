// The transcript panel (FR-X-15): follow the present line, click to seek, search. Words are shown as
// plain text.
import { useEffect, useRef, useState } from "react";

import { getJson } from "../api";
import { time as clock } from "../pages/Chapters";
import { strings } from "../strings";
import type { TranscriptSegment } from "../types";

interface Props {
  id: string;
  now: number;
  seek: (seconds: number) => void;
}

export function Transcript({ id, now, seek }: Props) {
  const [segments, setSegments] = useState<TranscriptSegment[]>([]);
  const [query, setQuery] = useState("");
  const list = useRef<HTMLOListElement>(null);

  useEffect(() => {
    let live = true;
    // A lesson without a usable transcript answers 404: then there is no panel.
    getJson<{ segments?: TranscriptSegment[] }>(`lessons/${id}/player/transcript`)
      .then((data) => live && setSegments(data.segments ?? []))
      .catch(() => live && setSegments([]));
    return () => {
      live = false;
    };
  }, [id]);

  const at = segments.filter((s) => s.start <= now).length - 1;
  const wanted = query.trim().toLocaleLowerCase();
  // Keep the present line in view by scrolling the list only, never the page, and without animation.
  useEffect(() => {
    const box = list.current;
    const line = box?.querySelector<HTMLElement>('[aria-current="true"]');
    if (box && line && wanted === "") box.scrollTop = line.offsetTop - box.clientHeight / 2;
  }, [at, wanted]);

  if (segments.length === 0) return null;
  const found = segments
    .map((s, i) => ({ ...s, i }))
    .filter((s) => s.text.toLocaleLowerCase().includes(wanted));
  return (
    <section className="player-transcript">
      <label>
        {strings.playerSearch}{" "}
        <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} />
      </label>
      {found.length === 0 && <p role="status">{strings.playerNoMatch}</p>}
      <ol ref={list} aria-label={strings.playerTranscript}>
        {found.map((s) => (
          <li key={s.i}>
            <button
              type="button"
              aria-current={s.i === at ? "true" : undefined}
              onClick={() => seek(s.start)}
            >
              {clock(s.start)} {s.text}
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}
