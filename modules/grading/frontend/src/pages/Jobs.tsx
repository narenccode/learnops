import { useRef, useState } from "react";

import { ApiError, getJson, postJson } from "../api";
import { when } from "../format";
import { submissionHref } from "../router";
import { strings } from "../strings";
import type { FetchQueued, Job, JobList } from "../types";
import { Problem } from "./Problem";
import { useLoad } from "./useLoad";

type Failure = { message: string; hint: string } | null;

function failureOf(error: unknown): Failure {
  return error instanceof ApiError
    ? { message: error.message, hint: error.hint }
    : { message: strings.somethingWentWrong, hint: "" };
}

/** The status page (PRD UI-04; design §6.1): start a fetch, see the course's jobs with their attempts
 * and the worker's heartbeat, and cancel a waiting job or a running check. Everything shown comes from the
 * service, so the page can be left and opened again later. */
export function Jobs({ course }: { course: string }) {
  const [round, setRound] = useState(0);
  const [said, setSaid] = useState("");
  const base = `courses/${encodeURIComponent(course)}`;
  const state = useLoad(() => getJson<JobList>(`${base}/jobs?limit=50`), [course], round);
  const reload = (message: string) => {
    setSaid(message);
    setRound((n) => n + 1);
  };

  return (
    <section aria-labelledby="jobs-title">
      <h2 id="jobs-title">{strings.jobsTitle}</h2>
      <p className="hint">{strings.jobsIntro}</p>
      <Fetch base={base} onQueued={reload} />
      <p role="status" className="saved">
        {said}
      </p>
      <div className="buttons">
        <button type="button" onClick={() => reload("")}>
          {strings.refresh}
        </button>
      </div>
      {state.status === "loading" && <p>{strings.loading}</p>}
      {state.status === "failed" && <Problem message={state.message} hint={state.hint} />}
      {state.status === "ready" && (
        <JobTable list={state.data} base={base} onCancelled={() => reload(strings.cancelled)} />
      )}
    </section>
  );
}

function Fetch({ base, onQueued }: { base: string; onQueued: (message: string) => void }) {
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure>(null);

  async function start() {
    setBusy(true);
    setFailure(null);
    try {
      const answer = await postJson<FetchQueued>(`${base}/fetch`);
      onQueued(answer.new ? strings.fetchQueued : strings.fetchAlready);
    } catch (error) {
      setFailure(failureOf(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fetch">
      <p className="hint">{strings.fetchHint}</p>
      <button type="button" disabled={busy} onClick={() => void start()}>
        {busy ? strings.saving : strings.fetchStart}
      </button>
      {failure !== null && <Problem message={failure.message} hint={failure.hint} />}
    </div>
  );
}

function JobTable({
  list,
  base,
  onCancelled,
}: {
  list: JobList;
  base: string;
  onCancelled: () => void;
}) {
  if (list.jobs.length === 0) return <p>{strings.jobsEmpty}</p>;
  return (
    <>
      <table className="cards jobs">
        <thead>
          <tr>
            <th scope="col">{strings.columnJob}</th>
            <th scope="col">{strings.columnJobStatus}</th>
            <th scope="col">{strings.columnAttempts}</th>
            <th scope="col">{strings.columnStarted}</th>
            <th scope="col">{strings.columnWorker}</th>
            <th scope="col">{strings.columnJobAction}</th>
          </tr>
        </thead>
        <tbody>
          {list.jobs.map((job) => (
            <JobRow key={job.job} job={job} base={base} onCancelled={onCancelled} />
          ))}
        </tbody>
      </table>
      {list.more && <p className="hint">{strings.jobsMore}</p>}
    </>
  );
}

function JobRow({ job, base, onCancelled }: { job: Job; base: string; onCancelled: () => void }) {
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure>(null);
  const button = useRef<HTMLButtonElement>(null);
  const type = strings.jobTypes[job.type] ?? job.type;

  async function cancel() {
    setBusy(true);
    setFailure(null);
    try {
      await postJson(`${base}/jobs/${encodeURIComponent(job.job)}/cancel`);
      onCancelled();
    } catch (error) {
      setFailure(failureOf(error));
      button.current?.focus();
    } finally {
      setBusy(false);
    }
  }

  return (
    <tr>
      <th scope="row" data-label={strings.columnJob}>
        {type}
        <br />
        <small>{when(job.created_at)}</small>
        {job.version !== null && (
          <>
            <br />
            <a href={submissionHref(job.version)}>{strings.openJobSubmission}</a>
          </>
        )}
      </th>
      <td data-label={strings.columnJobStatus}>
        {strings.jobStatuses[job.status] ?? job.status}
        {job.error_code !== null && (
          <>
            <br />
            <small>{strings.jobErrorCode(job.error_code)}</small>
          </>
        )}
      </td>
      <td data-label={strings.columnAttempts}>
        {strings.attemptsOf(job.attempts, job.max_attempts)}
      </td>
      <td data-label={strings.columnStarted}>
        {job.started_at === null ? strings.notYet : when(job.started_at)}
      </td>
      <td data-label={strings.columnWorker}>
        {job.worker_last_seen === null ? strings.noWorker : when(job.worker_last_seen)}
      </td>
      <td data-label={strings.columnJobAction}>
        {(job.status === "queued" || (job.status === "running" && job.type === "check")) && (
          <button
            type="button"
            ref={button}
            disabled={busy}
            aria-label={strings.cancelLabel(type, when(job.created_at))}
            onClick={() => void cancel()}
          >
            {busy ? strings.saving : strings.cancel}
          </button>
        )}
        {failure !== null && <Problem message={failure.message} hint={failure.hint} />}
      </td>
    </tr>
  );
}
