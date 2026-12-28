import { useEffect, useRef, useState } from "react";

import { ApiError, getJson, postJson } from "../api";
import { pageHref, submissionHref } from "../router";
import { strings } from "../strings";
import type { SubmissionPage, SubmissionRow } from "../types";
import { Problem } from "./Problem";
import { useLoad } from "./useLoad";

/** The course's submissions, 50 a page, approving the unchanged drafts in bulk, and asking for the approved
 * grades to be written (design §6.1, PRD C3.4, FR-G-07, FR-G-06). The list loads again after either, to
 * show the new states. */
export function SubmissionList({ course, page }: { course: string; page: number }) {
  const [round, setRound] = useState(0);
  const state = useLoad(
    () =>
      getJson<SubmissionPage>(
        `courses/${encodeURIComponent(course)}/submissions?page=${String(page)}`,
      ),
    [course, page],
    round,
  );

  return (
    <section aria-labelledby="submissions-title">
      <h2 id="submissions-title">{strings.submissionsTitle}</h2>
      <p className="hint">{strings.submissionsIntro}</p>
      <ApproveUnchanged course={course} onDone={() => setRound((n) => n + 1)} />
      <WriteApproved course={course} onDone={() => setRound((n) => n + 1)} />
      {state.status === "loading" && <p>{strings.loading}</p>}
      {state.status === "failed" && <Problem message={state.message} hint={state.hint} />}
      {state.status === "ready" && <Table data={state.data} />}
    </section>
  );
}

function Table({ data }: { data: SubmissionPage }) {
  if (data.total === 0) return <p>{strings.submissionsEmpty}</p>;
  const from = (data.page - 1) * data.page_size + 1;
  const to = from + data.submissions.length - 1;
  const pages = Math.max(1, Math.ceil(data.total / data.page_size));
  return (
    <>
      <p>{strings.submissionsCount(data.total, from, Math.max(from, to))}</p>
      <table className="cards submissions">
        <thead>
          <tr>
            <th scope="col">{strings.columnLearner}</th>
            <th scope="col">{strings.columnAssignment}</th>
            <th scope="col">{strings.columnDraft}</th>
            <th scope="col">{strings.columnFlags}</th>
            <th scope="col">{strings.columnState}</th>
          </tr>
        </thead>
        <tbody>
          {data.submissions.map((row) => (
            <Row key={row.version} row={row} />
          ))}
        </tbody>
      </table>
      {pages > 1 && <Pagination page={data.page} pages={pages} />}
    </>
  );
}

function Row({ row }: { row: SubmissionRow }) {
  const similar = row.similar ?? 0;
  const attention = row.flagged + row.unavailable + similar > 0;
  return (
    <tr>
      {/* data-label names the column on a phone, where each row is shown as a card (UI-02). */}
      <th scope="row" data-label={strings.columnLearner}>
        <a href={submissionHref(row.version)} aria-label={strings.openSubmission(row.learner)}>
          {strings.learnerLabel(row.learner)}
        </a>
      </th>
      <td data-label={strings.columnAssignment}>{row.assignment}</td>
      <td data-label={strings.columnDraft}>
        {row.draft_total === null ? (
          <span aria-label={strings.noDraftTotalLabel}>{strings.noDraftTotal}</span>
        ) : (
          row.draft_total
        )}
      </td>
      <td data-label={strings.columnFlags} className={attention ? "attention" : undefined}>
        {strings.flags(row.flagged, row.unavailable, similar)}
      </td>
      <td data-label={strings.columnState}>
        {strings.states[row.state] ?? row.state}
        {row.draft !== null && strings.draftStatus[row.draft] !== undefined && (
          <>
            <br />
            <small className="problem">{strings.draftStatus[row.draft]}</small>
          </>
        )}
      </td>
    </tr>
  );
}

function Pagination({ page, pages }: { page: number; pages: number }) {
  return (
    <nav aria-label={strings.pagination} className="pagination">
      {page > 1 && <a href={pageHref(page - 1)}>{strings.previousPage}</a>}
      <span aria-current="page">{strings.pageOf(page, pages)}</span>
      {page < pages && <a href={pageHref(page + 1)}>{strings.nextPage}</a>}
    </nav>
  );
}

interface Unchanged {
  approved: number;
  versions: string[];
  skipped: Record<string, number>;
}

/** Approve every clean submission of the course as drafted (FR-G-07). A second, explicit step confirms
 * it; the answer says how many were approved and how many are left to decide one by one. */
function ApproveUnchanged({ course, onDone }: { course: string; onDone: () => void }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");
  const [failure, setFailure] = useState<{ message: string; hint: string } | null>(null);
  const start = useRef<HTMLButtonElement>(null);

  async function approve() {
    setBusy(true);
    setFailure(null);
    try {
      const answer = await postJson<Unchanged>(
        `courses/${encodeURIComponent(course)}/approve-unchanged`,
      );
      const left = Object.values(answer.skipped).reduce((sum, n) => sum + n, 0);
      const similar = answer.skipped.similar ?? 0;
      setDone(
        strings.bulkDone(answer.approved, left) +
          (similar > 0 ? ` ${strings.bulkSimilar(similar)}` : ""),
      );
      setAsking(false);
      onDone();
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
    <div className="bulk">
      <h3>{strings.bulkTitle}</h3>
      <p className="hint">{strings.bulkIntro}</p>
      <button
        type="button"
        ref={start}
        aria-expanded={asking}
        aria-controls="bulk-confirm-group"
        onClick={() => {
          setDone("");
          setAsking(true);
        }}
      >
        {strings.bulkStart}
      </button>
      {asking && (
        <div role="group" id="bulk-confirm-group" aria-labelledby="bulk-confirm">
          <p id="bulk-confirm">{strings.bulkConfirmText}</p>
          <div className="buttons">
            <button type="button" disabled={busy} onClick={() => void approve()}>
              {busy ? strings.saving : strings.bulkConfirm}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setAsking(false);
                start.current?.focus();
              }}
            >
              {strings.bulkCancel}
            </button>
          </div>
        </div>
      )}
      <p role="status" className="saved">
        {done}
      </p>
      {failure !== null && <Problem message={failure.message} hint={failure.hint} />}
    </div>
  );
}

interface Queued {
  queued: number;
  waiting: number;
  already_queued: number;
  refused: Record<string, number>;
}

/** Ask for every fully approved submission of the course to be written to Moodle (FR-G-06). The route only
 * queues the jobs: the write worker checks Moodle again and sends each grade as ready for release, and
 * nothing here releases a grade. A second, explicit step confirms it. */
function WriteApproved({ course, onDone }: { course: string; onDone: () => void }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");
  const [failure, setFailure] = useState<{ message: string; hint: string } | null>(null);
  const start = useRef<HTMLButtonElement>(null);
  const yes = useRef<HTMLButtonElement>(null);

  // The confirm button is disabled while the request runs, which drops focus: once a refusal is shown
  // and the button is enabled again, put focus back on it so the mentor can ask again.
  useEffect(() => {
    if (failure !== null && !busy) yes.current?.focus();
  }, [failure, busy]);

  async function write() {
    setBusy(true);
    setFailure(null);
    try {
      const answer = await postJson<Queued>(`courses/${encodeURIComponent(course)}/write`);
      const refused = Object.keys(answer.refused).length > 0;
      const said =
        answer.queued > 0
          ? `${strings.writeBulkDone(answer.queued, answer.waiting, answer.already_queued)} ${strings.writeBulkNext}`
          : strings.writeBulkNone(answer.waiting);
      setDone(refused ? `${said} ${strings.writeBulkRefusals(answer.refused)}` : said);
      setAsking(false);
      // The confirmation unmounts: keep the keyboard user's place on the button that opened it.
      start.current?.focus();
      onDone();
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
    <section className="bulk" aria-labelledby="write-approved-title">
      <h3 id="write-approved-title">{strings.writeBulkTitle}</h3>
      <p className="hint">{strings.writeBulkIntro}</p>
      <button
        type="button"
        ref={start}
        aria-expanded={asking}
        aria-controls="write-confirm-group"
        onClick={() => {
          setDone("");
          setAsking(true);
        }}
      >
        {strings.writeBulkStart}
      </button>
      {asking && (
        <div role="group" id="write-confirm-group" aria-labelledby="write-confirm">
          <p id="write-confirm">{strings.writeBulkConfirmText}</p>
          <div className="buttons">
            <button type="button" ref={yes} disabled={busy} onClick={() => void write()}>
              {busy ? strings.saving : strings.writeBulkConfirm}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setAsking(false);
                start.current?.focus();
              }}
            >
              {strings.writeBulkCancel}
            </button>
          </div>
        </div>
      )}
      <p role="status" className="saved">
        {done}
      </p>
      {failure !== null && <Problem message={failure.message} hint={failure.hint} />}
    </section>
  );
}
