import { useRef, useState } from "react";

import { ApiError, getJson, postJson } from "../api";
import { when } from "../format";
import { strings } from "../strings";
import type { AssignmentList, CourseAssignment } from "../types";
import { Problem } from "./Problem";
import { useLoad } from "./useLoad";

// PRD B1.2 rule 6, the same rule the service checks (assignment_route.py); the service has the last word.
const IDNUMBER = /^[a-z0-9]+(-[a-z0-9]+)*$/;
const IDNUMBER_MAX_CHARS = 100;

type Failure = { message: string; hint: string } | null;

/** The course's assignments and the mentor's one-time confirmation of which B1 assignment each is
 * (FR-G-01; design §4.1, §6.1). The id is typed: the list of the course's B1 assignments comes from
 * Studio, which has no route for it yet. */
export function Assignments({ course }: { course: string }) {
  const [round, setRound] = useState(0);
  const [said, setSaid] = useState("");
  const base = `courses/${encodeURIComponent(course)}/assignments`;
  const state = useLoad(() => getJson<AssignmentList>(base), [course], round);
  const onConfirmed = (message: string) => {
    setSaid(message);
    setRound((n) => n + 1);
  };
  return (
    <section aria-labelledby="assignments-title">
      <h2 id="assignments-title">{strings.assignmentsTitle}</h2>
      <p className="hint">{strings.assignmentsIntro}</p>
      <p role="status" className="saved">
        {said}
      </p>
      {state.status === "loading" && <p>{strings.loading}</p>}
      {state.status === "failed" && <Problem message={state.message} hint={state.hint} />}
      {state.status === "ready" &&
        (state.data.assignments.length === 0 ? (
          <p>{strings.assignmentsEmpty}</p>
        ) : (
          <ul className="assignments">
            {state.data.assignments.map((a) => (
              <Item key={a.cmid} assignment={a} base={base} onConfirmed={onConfirmed} />
            ))}
          </ul>
        ))}
    </section>
  );
}

function Item({
  assignment,
  base,
  onConfirmed,
}: {
  assignment: CourseAssignment;
  base: string;
  onConfirmed: (message: string) => void;
}) {
  const [value, setValue] = useState("");
  const [bad, setBad] = useState(false);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure>(null);
  const start = useRef<HTMLButtonElement>(null);
  const id = `b1-${String(assignment.cmid)}`;
  const idnumber = value.trim();

  function ask() {
    setFailure(null);
    const ok = idnumber.length <= IDNUMBER_MAX_CHARS && IDNUMBER.test(idnumber);
    setBad(!ok);
    setAsking(ok);
  }

  async function confirm() {
    setBusy(true);
    setFailure(null);
    try {
      await postJson(`${base}/${String(assignment.cmid)}/confirm`, { b1_idnumber: idnumber });
      setAsking(false);
      onConfirmed(strings.assignmentDone(assignment.name, idnumber));
    } catch (error) {
      setFailure(
        error instanceof ApiError
          ? { message: error.message, hint: error.hint }
          : { message: strings.somethingWentWrong, hint: "" },
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <li>
      <h3>{assignment.name}</h3>
      <p>
        {strings.assignmentStatuses[assignment.status] ?? assignment.status}
        {" · "}
        {strings.assignmentMaxGrade(assignment.max_grade)}
        {" · "}
        {strings.assignmentCriteria(assignment.criteria)}
        <br />
        <small>{strings.assignmentSeen(when(assignment.seen_at))}</small>
      </p>
      {assignment.confirmed !== null ? (
        <p className="pass">
          {strings.assignmentConfirmed(
            assignment.confirmed.b1_idnumber,
            when(assignment.confirmed.confirmed_at),
          )}
        </p>
      ) : (
        <>
          <p className="attention">{strings.assignmentNotConfirmed}</p>
          <label htmlFor={id}>{strings.assignmentIdLabel(assignment.name)}</label>
          <input
            id={id}
            type="text"
            value={value}
            maxLength={IDNUMBER_MAX_CHARS}
            autoComplete="off"
            spellCheck={false}
            aria-describedby={`${id}-hint`}
            aria-invalid={bad}
            onChange={(event) => {
              setValue(event.target.value);
              setBad(false);
              setAsking(false);
            }}
          />
          <p id={`${id}-hint`} className="hint">
            {strings.assignmentIdHint}
          </p>
          {bad && <p className="problem">{strings.assignmentIdBad}</p>}
          <div className="buttons">
            <button type="button" ref={start} disabled={busy} onClick={ask}>
              {strings.assignmentConfirmStart}
            </button>
          </div>
          {asking && (
            <div role="group" aria-labelledby={`${id}-ask`}>
              <p id={`${id}-ask`}>{strings.assignmentConfirmText(assignment.name, idnumber)}</p>
              <div className="buttons">
                <button type="button" disabled={busy} onClick={() => void confirm()}>
                  {busy ? strings.saving : strings.assignmentConfirm}
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    setAsking(false);
                    start.current?.focus();
                  }}
                >
                  {strings.assignmentCancel}
                </button>
              </div>
            </div>
          )}
          {failure !== null && <Problem message={failure.message} hint={failure.hint} />}
        </>
      )}
    </li>
  );
}
