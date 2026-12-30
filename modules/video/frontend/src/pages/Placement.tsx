// Which lesson this Moodle activity opens (FR-X-01, design 3.7). Shown only when the route answers.
import { useEffect, useState } from "react";

import { ApiError, getJson, putJson } from "../api";
import { strings } from "../strings";
import type { Lesson } from "../types";

interface Choice {
  lesson: string | null;
  can_set: boolean;
}

const read = () => getJson<Choice>("placement");

/** A launch arrives on the first page: go on to the chosen lesson. Any other address is left alone. */
export async function openPlacement(): Promise<void> {
  const first = () => window.location.hash === "";
  if (!first()) return;
  try {
    const { lesson } = await read();
    if (lesson && first()) window.location.hash = `#/play/${lesson}`;
  } catch {
    // The player is off or this launch has no placement: the lesson list is the page.
  }
}

export function Placement() {
  const [choice, setChoice] = useState<Choice | null>(null);
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [picked, setPicked] = useState("");
  const [note, setNote] = useState("");

  useEffect(() => {
    let live = true;
    read()
      .then(async (found) => {
        if (!live || typeof found.can_set !== "boolean") return;
        setChoice(found);
        setPicked(found.lesson ?? "");
        if (!found.can_set) return;
        const body = await getJson<{ lessons: Lesson[] }>("lessons");
        if (live) setLessons(body.lessons.filter((l) => l.state === "ready"));
      })
      .catch(() => live && setChoice(null));
    return () => {
      live = false;
    };
  }, []);

  async function save() {
    try {
      setChoice(await putJson<Choice>("placement", { lesson: picked }));
      setNote(strings.placementSaved);
    } catch (error) {
      setNote(error instanceof ApiError ? error.message : strings.somethingWentWrong);
    }
  }

  if (choice === null) return null;
  return (
    <section aria-labelledby="placement-title">
      <h2 id="placement-title">{strings.placementTitle}</h2>
      {choice.lesson && (
        <p>
          <a href={`#/play/${choice.lesson}`}>{strings.placementOpen}</a>
        </p>
      )}
      {choice.can_set && (
        <p>
          <label>
            {strings.placementChoose}{" "}
            <select value={picked} onChange={(e) => setPicked(e.target.value)}>
              <option value="">{strings.placementNone}</option>
              {lessons.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.title}
                </option>
              ))}
            </select>
          </label>{" "}
          <button type="button" disabled={picked === ""} onClick={() => void save()}>
            {strings.placementSave}
          </button>
        </p>
      )}
      <p role="status">{note}</p>
    </section>
  );
}
