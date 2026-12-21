import { useEffect, useId, useRef, useState, type FormEvent } from "react";

import { ApiError, postJson } from "../api";
import { strings } from "../strings";
import type { Criterion } from "../types";
import { Problem } from "./Problem";

interface Props {
  path: string; // courses/<c>/submissions/<v>
  draftSet: string; // the draft set shown: a newer one is refused (409 draft_changed), never decided unseen
  criterion: Criterion;
  onSaved: (message: string) => void;
}

// The decisions the write counts as an approval (design §5.3).
const APPROVED = new Set(["approve", "edit"]);
// The service's limit on feedback (modules/grading/grading/web/decision_route.py).
const FEEDBACK_MAX = 10000;

type Failure = { message: string; hint: string } | null;

function failureOf(error: unknown): Failure {
  return error instanceof ApiError
    ? { message: error.message, hint: error.hint }
    : { message: strings.somethingWentWrong, hint: "" };
}

/** Approve, edit, reject or revoke one criterion (FR-G-05). Each decision names the decision it
 * replaces (`based_on_event_id`, none before the first), so a decision someone else made meanwhile is
 * never overwritten: the service answers 409 and the typed text stays in the form (design §6.1). The
 * buttons follow the service's rules: an approved criterion offers Revoke instead of Approve, and a
 * rejected one does not offer Reject again. */
export function Decide({ path, draftSet, criterion, onSaved }: Props) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure>(null);
  const editButton = useRef<HTMLButtonElement>(null);
  const returnFocus = useRef(false);
  const based = criterion.decision?.event ?? null;
  const action = criterion.decision?.action ?? null;
  const approved = action !== null && APPROVED.has(action);

  // Closing the form puts focus back on its Edit button, so a keyboard user stays in place (UI-07).
  useEffect(() => {
    if (!editing && returnFocus.current) {
      returnFocus.current = false;
      editButton.current?.focus();
    }
  }, [editing]);

  function close() {
    returnFocus.current = true;
    setEditing(false);
  }
  const url = `${path}/criteria/${encodeURIComponent(criterion.key)}`;

  async function send(chosen: "approve" | "reject" | "revoke") {
    setBusy(true);
    setFailure(null);
    try {
      await postJson(`${url}/${chosen}`, { based_on_event_id: based, draft_set: draftSet });
      onSaved(strings.decisionSaved(criterion.name));
    } catch (error) {
      setFailure(failureOf(error));
    } finally {
      setBusy(false);
    }
  }

  if (editing) {
    return (
      <EditForm
        url={url}
        criterion={criterion}
        based={based}
        draftSet={draftSet}
        onCancel={close}
        onSaved={(message) => {
          close();
          onSaved(message);
        }}
      />
    );
  }
  return (
    <div className="decide">
      <div className="buttons">
        {!approved && (
          <button
            type="button"
            disabled={busy || criterion.draft?.score == null}
            aria-label={strings.approveLabel(criterion.name)}
            onClick={() => void send("approve")}
          >
            {busy ? strings.saving : strings.approve}
          </button>
        )}
        <button
          type="button"
          ref={editButton}
          disabled={busy}
          aria-label={strings.editLabel(criterion.name)}
          onClick={() => setEditing(true)}
        >
          {strings.edit}
        </button>
        {approved && (
          <button
            type="button"
            disabled={busy}
            aria-label={strings.revokeLabel(criterion.name)}
            onClick={() => void send("revoke")}
          >
            {busy ? strings.saving : strings.revoke}
          </button>
        )}
        {action !== "reject" && (
          <button
            type="button"
            disabled={busy}
            aria-label={strings.rejectLabel(criterion.name)}
            onClick={() => void send("reject")}
          >
            {strings.reject}
          </button>
        )}
      </div>
      {failure !== null && <Problem message={failure.message} hint={failure.hint} />}
    </div>
  );
}

function EditForm({
  url,
  criterion,
  based,
  draftSet,
  onCancel,
  onSaved,
}: {
  url: string;
  criterion: Criterion;
  based: string | null;
  draftSet: string;
  onCancel: () => void;
  onSaved: (message: string) => void;
}) {
  const id = useId();
  const start = criterion.decision?.score ?? criterion.draft?.score ?? null;
  const [score, setScore] = useState(start === null ? "" : String(start));
  const [feedback, setFeedback] = useState(
    criterion.decision?.feedback ?? criterion.draft?.feedback ?? "",
  );
  const [scoreError, setScoreError] = useState("");
  const [feedbackError, setFeedbackError] = useState("");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure>(null);
  const scoreInput = useRef<HTMLInputElement>(null);

  // The form opens where the Edit button was, so focus moves into it (UI-07).
  useEffect(() => {
    scoreInput.current?.focus();
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const value = Number(score);
    const badScore =
      score.trim() === ""
        ? strings.scoreMissing
        : !Number.isFinite(value) || value < 0 || value > criterion.points
          ? strings.scoreOutOfRange(criterion.points)
          : "";
    const badFeedback =
      feedback.trim() === ""
        ? strings.feedbackMissing
        : feedback.length > FEEDBACK_MAX
          ? strings.feedbackTooLong(FEEDBACK_MAX)
          : "";
    setScoreError(badScore);
    setFeedbackError(badFeedback);
    if (badScore !== "" || badFeedback !== "") return;
    setBusy(true);
    setFailure(null);
    try {
      await postJson(`${url}/edit`, {
        based_on_event_id: based,
        draft_set: draftSet,
        score: value,
        feedback,
      });
      onSaved(strings.decisionSaved(criterion.name));
    } catch (error) {
      // The typed score and feedback stay in the form (design §6.1).
      setFailure(failureOf(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="edit" onSubmit={(event) => void submit(event)} noValidate>
      <fieldset>
        <legend>{strings.editTitle(criterion.name)}</legend>
        <label htmlFor={`${id}-score`}>{strings.editScore(criterion.points)}</label>
        <input
          ref={scoreInput}
          id={`${id}-score`}
          type="number"
          inputMode="decimal"
          min={0}
          max={criterion.points}
          step="any"
          value={score}
          aria-invalid={scoreError !== ""}
          aria-describedby={scoreError !== "" ? `${id}-score-error` : undefined}
          onChange={(event) => setScore(event.target.value)}
        />
        {scoreError !== "" && (
          <p id={`${id}-score-error`} className="problem">
            {scoreError}
          </p>
        )}
        <label htmlFor={`${id}-feedback`}>{strings.editFeedback}</label>
        <textarea
          id={`${id}-feedback`}
          rows={4}
          value={feedback}
          aria-invalid={feedbackError !== ""}
          aria-describedby={feedbackError !== "" ? `${id}-feedback-error` : undefined}
          onChange={(event) => setFeedback(event.target.value)}
        />
        {feedbackError !== "" && (
          <p id={`${id}-feedback-error`} className="problem">
            {feedbackError}
          </p>
        )}
        {failure !== null && <Problem message={failure.message} hint={failure.hint} />}
        <div className="buttons">
          <button type="submit" disabled={busy}>
            {busy ? strings.saving : strings.editSave}
          </button>
          <button type="button" disabled={busy} onClick={onCancel}>
            {strings.editCancel}
          </button>
        </div>
      </fieldset>
    </form>
  );
}
