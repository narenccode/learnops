import { useState } from "react";

import { patchJson } from "../api";
import { fill, strings } from "../strings";
import type { Chapter } from "../types";
import { useAction } from "./useAction";

export function time(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  const h = Math.floor(whole / 3600);
  const m = Math.floor((whole % 3600) / 60);
  const s = whole % 60;
  const two = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${two(m)}:${two(s)}` : `${m}:${two(s)}`;
}

interface Props {
  lessonId: string;
  chapters: Chapter[];
  changed: () => void;
}

/** Edit chapter titles only: the times are shown and never sent (design Q4, FR-V-05). */
export function Chapters({ lessonId, chapters, changed }: Props) {
  const [titles, setTitles] = useState(() => chapters.map((c) => c.title));
  const action = useAction();

  if (chapters.length === 0) return <p>{strings.chaptersNone}</p>;

  async function save() {
    const ok = await action.run(async () => {
      const answer = await patchJson<{ changed: number }>(`lessons/${lessonId}/chapters`, {
        titles,
      });
      return answer.changed === 0
        ? strings.titlesUnchanged
        : fill(strings.titlesSaved, { count: answer.changed });
    });
    if (ok) changed();
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <p className="hint">{strings.chaptersHelp}</p>
      {chapters.map((chapter, index) => (
        <label key={chapter.start}>
          {fill(strings.chapterTitle, { time: time(chapter.start) })}
          <input
            value={titles[index] ?? ""}
            maxLength={200}
            onChange={(event) =>
              setTitles(titles.map((title, i) => (i === index ? event.target.value : title)))
            }
          />
        </label>
      ))}
      <button type="submit" disabled={action.busy}>
        {action.busy ? strings.savingTitles : strings.saveTitles}
      </button>
      <p
        role={action.failed ? "alert" : "status"}
        aria-live="polite"
        className={action.failed ? "problem" : "note"}
      >
        {action.note}
      </p>
    </form>
  );
}
