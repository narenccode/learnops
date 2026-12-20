import { getJson } from "../api";
import { pageHref, submissionHref } from "../router";
import { strings } from "../strings";
import type { SubmissionPage, SubmissionRow } from "../types";
import { Problem } from "./Problem";
import { useLoad } from "./useLoad";

/** The course's submissions, 50 a page (design §6.1, PRD C3.4). Read only in this version. */
export function SubmissionList({ course, page }: { course: string; page: number }) {
  const state = useLoad(
    () =>
      getJson<SubmissionPage>(
        `courses/${encodeURIComponent(course)}/submissions?page=${String(page)}`,
      ),
    [course, page],
  );

  return (
    <section aria-labelledby="submissions-title">
      <h2 id="submissions-title">{strings.submissionsTitle}</h2>
      <p className="hint">{strings.submissionsIntro}</p>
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
  const attention = row.flagged + row.unavailable > 0;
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
        {strings.flags(row.flagged, row.unavailable)}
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
