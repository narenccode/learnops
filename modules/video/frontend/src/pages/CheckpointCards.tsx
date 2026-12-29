import { useState } from "react";

import { fill, strings } from "../strings";
import type { Checkpoint, CheckpointQuestion } from "../types";
import { time } from "./Chapters";
import { useAction } from "./useAction";

/** What the cards do. `null` means every chapter (draft) or every draft (approve). The page that
 * uses the cards supplies these; they are not tied to routes here (design 15.5). */
export interface CheckpointActions {
  draft: (chapter: number | null) => Promise<void>;
  save: (chapter: number, questions: CheckpointQuestion[]) => Promise<void>;
  approve: (chapter: number | null) => Promise<void>;
  downloadHref: string;
}

interface Props {
  checkpoints: Checkpoint[];
  actions: CheckpointActions;
}

/** The review cards: each question is edited as plain text, and React writes it as text, never as
 * markup (design 15.7). Nothing is used until the mentor approves a chapter. */
export function CheckpointCards({ checkpoints, actions }: Props) {
  const top = useAction();
  const anyDraft = checkpoints.some((c) => c.state === "draft");
  const anyApproved = checkpoints.some((c) => c.state === "approved");

  return (
    <div>
      <p className="hint">{strings.checkpointsHelp}</p>
      <p>
        <button
          type="button"
          disabled={top.busy}
          onClick={() => void top.run(async () => (await actions.draft(null), ""))}
        >
          {strings.checkpointsDraftAll}
        </button>{" "}
        {anyDraft && (
          <button
            type="button"
            disabled={top.busy}
            onClick={() => void top.run(async () => (await actions.approve(null), ""))}
          >
            {strings.checkpointsApproveAll}
          </button>
        )}
      </p>
      <p
        role={top.failed ? "alert" : "status"}
        aria-live="polite"
        className={top.failed ? "problem" : "note"}
      >
        {top.note}
      </p>
      {checkpoints.length === 0 && <p>{strings.checkpointsNone}</p>}
      {checkpoints.map((checkpoint) => (
        <Card
          // A new key when the saved questions change, so the fields start from what is saved.
          key={`${checkpoint.chapter}:${checkpoint.state}:${JSON.stringify(checkpoint.questions)}`}
          checkpoint={checkpoint}
          actions={actions}
        />
      ))}
      {anyApproved ? (
        <p>
          <a href={actions.downloadHref}>{strings.checkpointsDownload}</a>
          <br />
          <small>{strings.checkpointsGradeNone}</small>
        </p>
      ) : (
        <p className="hint">{strings.checkpointsDownloadWait}</p>
      )}
    </div>
  );
}

function Card({ checkpoint, actions }: { checkpoint: Checkpoint; actions: CheckpointActions }) {
  const [questions, setQuestions] = useState<CheckpointQuestion[]>(checkpoint.questions);
  const action = useAction();
  const editable = checkpoint.state === "draft";
  const unsaved = JSON.stringify(questions) !== JSON.stringify(checkpoint.questions);
  const headingId = `checkpoint-${checkpoint.chapter}`;

  function change(index: number, next: Partial<CheckpointQuestion>) {
    setQuestions(questions.map((q, i) => (i === index ? { ...q, ...next } : q)));
  }

  return (
    <section aria-labelledby={headingId} className="checkpoint">
      <h4 id={headingId}>
        {fill(strings.checkpointChapter, {
          number: checkpoint.chapter,
          title: checkpoint.title,
          from: time(checkpoint.start),
          to: time(checkpoint.end),
        })}
      </h4>
      <p>
        <strong>{strings.checkpointStates[checkpoint.state]}</strong>
      </p>
      {checkpoint.state === "stale" && <p className="problem">{strings.checkpointsStale}</p>}
      {questions.map((q, index) => {
        const n = index + 1;
        const id = `${headingId}-q${n}`;
        return (
          <fieldset key={index} disabled={!editable || action.busy}>
            <label>
              {fill(strings.checkpointQuestion, { n })}
              <textarea
                id={`${id}-text`}
                value={q.question}
                rows={2}
                onChange={(event) => change(index, { question: event.target.value })}
              />
            </label>
            <label>
              {fill(strings.checkpointCorrect, { n })}
              <input
                id={`${id}-correct`}
                value={q.correct_answer}
                onChange={(event) => change(index, { correct_answer: event.target.value })}
              />
            </label>
            {q.distractors.map((wrong, d) => (
              <label key={d}>
                {fill(strings.checkpointWrong, { a: d + 1, n })}
                <input
                  id={`${id}-wrong${d + 1}`}
                  value={wrong}
                  onChange={(event) =>
                    change(index, {
                      distractors: q.distractors.map((w, i) => (i === d ? event.target.value : w)),
                    })
                  }
                />
              </label>
            ))}
            <label>
              {fill(strings.checkpointExplanation, { n })}
              <input
                id={`${id}-explanation`}
                value={q.explanation}
                onChange={(event) => change(index, { explanation: event.target.value })}
              />
            </label>
            {editable && (
              <button
                type="button"
                onClick={() => setQuestions(questions.filter((_, i) => i !== index))}
              >
                {strings.checkpointsDropQuestion}
              </button>
            )}
          </fieldset>
        );
      })}
      {editable && (
        <p>
          <button
            type="button"
            disabled={action.busy || !unsaved}
            onClick={() =>
              void action.run(async () => (await actions.save(checkpoint.chapter, questions), ""))
            }
          >
            {strings.checkpointsSave}
          </button>{" "}
          <button
            type="button"
            disabled={action.busy || unsaved || questions.length === 0}
            onClick={() =>
              void action.run(async () => (await actions.approve(checkpoint.chapter), ""))
            }
          >
            {strings.checkpointsApprove}
          </button>
          {unsaved && <span className="hint"> {strings.checkpointsUnsaved}</span>}
        </p>
      )}
      {checkpoint.state !== "draft" && (
        <p>
          <button
            type="button"
            disabled={action.busy}
            onClick={() =>
              void action.run(async () => (await actions.draft(checkpoint.chapter), ""))
            }
          >
            {strings.checkpointsDraftAgain}
          </button>
        </p>
      )}
      <p
        role={action.failed ? "alert" : "status"}
        aria-live="polite"
        className={action.failed ? "problem" : "note"}
      >
        {action.note}
      </p>
    </section>
  );
}
