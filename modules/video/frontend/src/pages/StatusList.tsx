import { useState } from "react";

import { getJson, postJson, ApiError } from "../api";
import { strings } from "../strings";
import type { Lesson } from "../types";
import { BbbPollNote } from "./BbbPollNote";
import { StateLabel } from "./StateLabel";
import { useLoad } from "./useLoad";

const BUSY = ["uploading", "queued", "processing"];
export const REFRESH_MS = 10_000;

export function StatusList() {
  const [state, refresh] = useLoad(
    () => getJson<{ lessons: Lesson[] }>("lessons").then((body) => body.lessons),
    (lessons) => (lessons.some((lesson) => BUSY.includes(lesson.state)) ? REFRESH_MS : null),
  );
  const [note, setNote] = useState("");
  const [retrying, setRetrying] = useState<string | null>(null);

  async function retry(id: string) {
    setRetrying(id);
    setNote("");
    try {
      await postJson(`lessons/${id}/retry`);
      setNote(strings.retryQueued);
      refresh();
    } catch (error) {
      setNote(error instanceof ApiError ? error.message : strings.somethingWentWrong);
    } finally {
      setRetrying(null);
    }
  }

  return (
    <section aria-labelledby="lessons-title">
      <h2 id="lessons-title">{strings.lessonsTitle}</h2>
      <p role="status" aria-live="polite" className="note">
        {note}
      </p>
      <BbbPollNote />
      {state.status === "loading" && <p>{strings.loading}</p>}
      {state.status === "failed" && <p role="alert">{state.message}</p>}
      {state.status === "ready" && state.data.length === 0 && <p>{strings.lessonsEmpty}</p>}
      {state.status === "ready" && state.data.length > 0 && (
        <>
          <p className="hint">{strings.lessonsAutoRefresh}</p>
          <table className="lessons">
            <thead>
              <tr>
                <th scope="col">{strings.columnLesson}</th>
                <th scope="col">{strings.columnState}</th>
                <th scope="col">{strings.columnActions}</th>
              </tr>
            </thead>
            <tbody>
              {state.data.map((lesson) => (
                <tr key={lesson.id}>
                  <td>
                    <strong>{lesson.title}</strong>
                    <br />
                    <small>{lesson.lesson}</small>
                  </td>
                  <td>
                    <StateLabel lesson={lesson} />
                    {lesson.state === "failed" && lesson.error !== null && (
                      <small className="problem">{lesson.error}</small>
                    )}
                  </td>
                  <td className="actions">
                    <a href={`#/lessons/${lesson.id}`}>{strings.open}</a>
                    {lesson.state === "failed" && (
                      <button
                        type="button"
                        disabled={retrying === lesson.id}
                        onClick={() => void retry(lesson.id)}
                      >
                        {retrying === lesson.id ? strings.retrying : strings.retry}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  );
}
