import { useEffect, useState } from "react";

import { getJson, readSession } from "../api";
import { strings } from "../strings";
import type { LessonDetail } from "../types";
import { Chapters } from "./Chapters";
import { CheckpointsSection } from "./CheckpointsSection";
import { Review } from "./Review";
import { Slides } from "./Slides";
import { Snippet } from "./Snippet";
import { StateLabel, stepName } from "./StateLabel";
import { REFRESH_MS } from "./StatusList";
import { useAction } from "./useAction";
import { useLoad } from "./useLoad";
import { postJson } from "../api";

const BUSY = ["uploading", "queued", "processing"];

export function LessonDetailPage({ id }: { id: string }) {
  const [state, refresh] = useLoad(
    () => getJson<LessonDetail>(`lessons/${id}`),
    (lesson) => (BUSY.includes(lesson.state) ? REFRESH_MS : null),
  );
  const [administrator, setAdministrator] = useState(false);
  const retry = useAction();

  useEffect(() => {
    // Only to decide whether to show "Process again"; the service refuses everyone else anyway.
    readSession()
      .then((session) => setAdministrator(session.role === "administrator"))
      .catch(() => setAdministrator(false));
  }, []);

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
              <button
                type="button"
                disabled={retry.busy}
                onClick={() =>
                  void retry
                    .run(async () => (await postJson(`lessons/${id}/retry`), strings.retryQueued))
                    .then((ok) => ok && refresh())
                }
              >
                {strings.retry}
              </button>
              <p role="status" aria-live="polite">
                {retry.note}
              </p>
            </div>
          )}
          <Review lesson={state.data} administrator={administrator} changed={refresh} />
          <section aria-labelledby="chapters-title">
            <h3 id="chapters-title">{strings.chaptersTitle}</h3>
            {/* A new key when the chapters change, so the fields start from the saved titles. */}
            <Chapters
              key={state.data.chapters.map((c) => c.title).join("\u0000")}
              lessonId={id}
              chapters={state.data.chapters}
              changed={refresh}
            />
          </section>
          {state.data.state === "ready" && state.data.review_state === "approved" && (
            <section aria-labelledby="checkpoints-title">
              <h3 id="checkpoints-title">{strings.checkpointsTitle}</h3>
              <CheckpointsSection lessonId={id} />
            </section>
          )}
          <Slides lesson={state.data} />
          <section aria-labelledby="captions-title">
            <h3 id="captions-title">{strings.captionsTitle}</h3>
            {state.data.captions_preview.length === 0 ? (
              <p>{strings.captionsNone}</p>
            ) : (
              <ul>
                {state.data.captions_preview.map((line, i) => (
                  <li key={i}>{line}</li>
                ))}
              </ul>
            )}
          </section>
          <section aria-labelledby="summary-title">
            <h3 id="summary-title">{strings.summaryTitle}</h3>
            {state.data.summary ? (
              <p className="summary">{state.data.summary}</p>
            ) : (
              <p>{strings.summaryNone}</p>
            )}
          </section>
          <section aria-labelledby="snippet-title">
            <h3 id="snippet-title">{strings.snippetTitle}</h3>
            <Snippet lesson={state.data} />
          </section>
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
