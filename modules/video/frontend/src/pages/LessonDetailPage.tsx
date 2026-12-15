import { useState } from "react";

import { ApiError, getJson, postJson } from "../api";
import { strings } from "../strings";
import type { LessonDetail } from "../types";
import { StateLabel, stepName } from "./StateLabel";
import { REFRESH_MS } from "./StatusList";
import { useLoad } from "./useLoad";

export function LessonDetailPage({ id }: { id: string }) {
  const [state, refresh] = useLoad(
    () => getJson<LessonDetail>(`lessons/${id}`),
    (lesson) => (["uploading", "queued", "processing"].includes(lesson.state) ? REFRESH_MS : null),
  );
  const [note, setNote] = useState("");

  async function retry() {
    setNote("");
    try {
      await postJson(`lessons/${id}/retry`);
      setNote(strings.retryQueued);
      refresh();
    } catch (error) {
      setNote(error instanceof ApiError ? error.message : strings.somethingWentWrong);
    }
  }

  return (
    <section aria-labelledby="lesson-title">
      <p>
        <a href="#/lessons">{strings.back}</a>
      </p>
      {state.status === "loading" && <p>{strings.loading}</p>}
      {state.status === "failed" && <p role="alert">{state.message}</p>}
      {state.status === "ready" && (
        <>
          <h2 id="lesson-title">{state.data.title}</h2>
          <p>
            <small>{state.data.lesson}</small>
          </p>
          <p>
            <StateLabel lesson={state.data} />
          </p>
          {state.data.state === "failed" && (
            <div role="alert" className="failure">
              <p>{strings.failedExplain}</p>
              {state.data.error !== null && <p className="problem">{state.data.error}</p>}
              <button type="button" onClick={() => void retry()}>
                {strings.retry}
              </button>
            </div>
          )}
          <p role="status" aria-live="polite" className="note">
            {note}
          </p>
          <h3>{strings.detailSteps}</h3>
          {state.data.steps.length === 0 ? (
            <p>{strings.noSteps}</p>
          ) : (
            <table className="lessons">
              <thead>
                <tr>
                  <th scope="col">{strings.columnStep}</th>
                  <th scope="col">{strings.columnState}</th>
                  <th scope="col">{strings.columnAttempts}</th>
                  <th scope="col">{strings.columnProblem}</th>
                </tr>
              </thead>
              <tbody>
                {state.data.steps.map((step) => (
                  <tr key={step.name}>
                    <td>{stepName(step.name)}</td>
                    <td>{step.state}</td>
                    <td>{step.attempts}</td>
                    <td>{step.error ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </section>
  );
}
