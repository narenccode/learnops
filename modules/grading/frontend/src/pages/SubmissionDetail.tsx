import { useState, type ReactNode } from "react";

import { ApiError, getJson, postJson } from "../api";
import { when } from "../format";
import { submissionHref } from "../router";
import { strings } from "../strings";
import type {
  CheckResult,
  Criterion,
  EvidenceItem,
  FlagMatches,
  Preview,
  SimilarityFlag,
  SubmissionDetail as Detail,
  WriteAttempt,
} from "../types";
import { Decide } from "./Decide";
import { Problem } from "./Problem";
import { useLoad } from "./useLoad";

// States in which decisions can no longer change (design §5.4): the write has the approvals, or a
// newer version replaced this one.
const PAST_REVIEW = new Set([
  "write_queued",
  "written",
  "write_unknown",
  "conflict",
  "refused",
  "stale",
]);

/** One submission: per criterion the draft, its evidence and checks, the decision with the buttons to
 * make it, and at the bottom what the write would send (design §6.1, PRD C3.4). Every learner or model
 * text is rendered as React text, so markup in it is shown, never run (design §9.5). After a decision
 * the page loads the submission again, so it always shows what the service recorded. */
export function SubmissionDetail({ course, version }: { course: string; version: string }) {
  const path = `courses/${encodeURIComponent(course)}/submissions/${encodeURIComponent(version)}`;
  const [round, setRound] = useState(0);
  const [saved, setSaved] = useState("");
  const state = useLoad(() => getJson<Detail>(path), [course, version], round);
  const onSaved = (message: string) => {
    setSaved(message);
    setRound((n) => n + 1);
  };
  return (
    <>
      <p>
        <a href="#/submissions">{strings.backToList}</a>
      </p>
      <p role="status" className="saved">
        {saved}
      </p>
      {state.status === "loading" && <p>{strings.loading}</p>}
      {state.status === "failed" && <Problem message={state.message} hint={state.hint} />}
      {state.status === "ready" && <Body detail={state.data} path={path} onSaved={onSaved} />}
    </>
  );
}

function Body({
  detail,
  path,
  onSaved,
}: {
  detail: Detail;
  path: string;
  onSaved: (message: string) => void;
}) {
  const set = detail.draft_set;
  const open = !PAST_REVIEW.has(detail.state);
  // Only a usable draft set can be decided, as only it is written (the service refuses the rest).
  const decidable = open && set?.status === "ok";
  return (
    <article aria-labelledby="detail-title">
      <h2 id="detail-title">{strings.detailTitle(detail.learner)}</h2>
      <dl className="facts">
        <dt>{strings.detailAssignment}</dt>
        <dd>{detail.assignment}</dd>
        <dt>{strings.detailState}</dt>
        <dd>{strings.states[detail.state] ?? detail.state}</dd>
      </dl>
      {set === null && <p>{strings.detailNoDraft}</p>}
      {set !== null && <p className="hint">{strings.detailDraftMade(when(set.created_at))}</p>}
      {set !== null && set.status === "unavailable" && (
        <p className="attention">{strings.detailDraftUnavailable}</p>
      )}
      {!open && <p className="hint">{strings.pastReview}</p>}
      {detail.write != null && (
        <WriteStatus write={detail.write} state={detail.state} path={path} onSaved={onSaved} />
      )}
      {(detail.similarity ?? []).length > 0 && (
        <Similarity flags={detail.similarity ?? []} path={path} onSaved={onSaved} />
      )}
      {decidable && <ApproveAll detail={detail} path={path} onSaved={onSaved} />}
      <section aria-labelledby="criteria-title">
        <h3 id="criteria-title">{strings.criteriaTitle}</h3>
        <p className="hint">{strings.learnerTextNote}</p>
        <table className="cards criteria">
          <thead>
            <tr>
              <th scope="col">{strings.columnCriterion}</th>
              <th scope="col">{strings.columnScore}</th>
              <th scope="col">{strings.columnFeedback}</th>
              <th scope="col">{strings.columnDecision}</th>
            </tr>
          </thead>
          <tbody>
            {detail.criteria.map((criterion) => (
              <CriterionRow
                key={criterion.key}
                criterion={criterion}
                decide={
                  decidable && set !== null ? (
                    <Decide path={path} draftSet={set.id} criterion={criterion} onSaved={onSaved} />
                  ) : null
                }
              />
            ))}
          </tbody>
        </table>
      </section>
      <PreviewBox preview={detail.preview ?? null} />
    </article>
  );
}

function CriterionRow({ criterion, decide }: { criterion: Criterion; decide: ReactNode }) {
  const draft = criterion.draft;
  const status = draft?.status ?? "unavailable";
  return (
    <tr>
      <th scope="row" data-label={strings.columnCriterion}>
        {criterion.name}
        <br />
        <small>
          {strings.fullMarksWhen}: {criterion.full_marks_when}
        </small>
        {criterion.judgement_only && (
          <>
            <br />
            <small>{strings.judgementOnly}</small>
          </>
        )}
      </th>
      <td data-label={strings.columnScore}>
        {draft?.score === null || draft === null
          ? `${strings.noScore} (${strings.pointsOnly(criterion.points)})`
          : strings.scoreOf(draft.score, criterion.points)}
        <br />
        <small className={status === "ok" ? undefined : "attention"}>
          {strings.draftStatuses[status] ?? status}
        </small>
        {draft !== null && draft.flags.length > 0 && (
          <ul className="flags">
            {draft.flags.map((flag) => (
              <li key={flag}>{strings.flagNames[flag] ?? flag}</li>
            ))}
          </ul>
        )}
      </td>
      <td data-label={strings.columnFeedback}>
        <p className="label">{strings.draftFeedback}</p>
        <p className="feedback">
          {draft !== null && draft.feedback !== "" ? draft.feedback : strings.noFeedback}
        </p>
        {draft !== null && draft.evidence.length > 0 && <Evidence items={draft.evidence} />}
        {criterion.checks.length > 0 && <Checks checks={criterion.checks} />}
      </td>
      <td data-label={strings.columnDecision}>
        {criterion.decision === null ? (
          strings.noDecision
        ) : (
          <>
            {strings.actions[criterion.decision.action] ?? criterion.decision.action}
            {criterion.decision.score !== null &&
              `: ${strings.scoreOf(criterion.decision.score, criterion.points)}`}
            <br />
            <small>{strings.decisionAt(when(criterion.decision.at))}</small>
          </>
        )}
        {decide}
      </td>
    </tr>
  );
}

function Evidence({ items }: { items: EvidenceItem[] }) {
  return (
    <>
      <p className="label">{strings.evidenceTitle}</p>
      <ul className="evidence">
        {items.map((item, i) => (
          <li key={`${item.kind}:${item.id}:${String(i)}`}>
            {item.kind === "check"
              ? strings.evidenceCheck(item.id)
              : strings.evidenceExcerpt(item.id)}
            {item.quote !== undefined && <LearnerText text={item.quote} />}
          </li>
        ))}
      </ul>
    </>
  );
}

function Checks({ checks }: { checks: CheckResult[] }) {
  return (
    <>
      <p className="label">{strings.checksTitle}</p>
      <ul className="checks">
        {checks.map((check) => (
          <li key={check.key}>
            <span className={check.result === "pass" ? "pass" : "attention"}>
              {strings.checkResults[check.result] ?? check.result}
            </span>
            {": "}
            {check.name}
            {check.arg !== null && ` ${strings.checkArg} ${check.arg}`}
            {check.reason !== null && <small> ({check.reason})</small>}
            {check.evidence !== null &&
              (check.learner_originated ? (
                <LearnerText text={check.evidence} />
              ) : (
                <pre className="evidence-text">{check.evidence}</pre>
              ))}
          </li>
        ))}
      </ul>
    </>
  );
}

/** Text from the learner's work, marked as such (design §9.5): data to read, never instructions. */
function LearnerText({ text }: { text: string }) {
  return (
    <figure className="learner-text">
      <figcaption>{strings.learnerText}</figcaption>
      <blockquote>{text}</blockquote>
    </figure>
  );
}

function PreviewBox({ preview }: { preview: Preview | null }) {
  return (
    <section aria-labelledby="preview-title" className="preview">
      <h3 id="preview-title">{strings.previewTitle}</h3>
      {preview === null ? (
        <p>{strings.previewNotYet}</p>
      ) : (
        <>
          <p className="hint">{strings.previewIntro}</p>
          <p className="total">{strings.previewTotal(preview.total, preview.points_total)}</p>
          <pre className="preview-text">{preview.text}</pre>
        </>
      )}
    </section>
  );
}

/** Approve every criterion as drafted, in one step, when all drafts are ready and none is decided
 * (FR-G-07). It names the draft set shown, so a newer draft is never approved unseen (409 draft_changed). */
function ApproveAll({
  detail,
  path,
  onSaved,
}: {
  detail: Detail;
  path: string;
  onSaved: (message: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<{ message: string; hint: string } | null>(null);
  const set = detail.draft_set;
  const clean =
    set !== null &&
    detail.criteria.length > 0 &&
    detail.criteria.every((c) => c.draft?.status === "ok" && c.decision === null);
  if (!clean) return null;

  async function approve() {
    setBusy(true);
    setFailure(null);
    try {
      await postJson(`${path}/approve-all?draft_set=${encodeURIComponent(set?.id ?? "")}`);
      onSaved(strings.approveAllDone);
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
    <div className="approve-all">
      <p className="hint">{strings.approveAllHint}</p>
      <button type="button" disabled={busy} onClick={() => void approve()}>
        {busy ? strings.saving : strings.approveAll}
      </button>
      {failure !== null && <Problem message={failure.message} hint={failure.hint} />}
    </div>
  );
}

/** The version's similarity flags (FR-G-04): each with the other submission to compare and, until a
 * mentor has looked, the button that records it. A flag is never a decision (PRD C3.11); acknowledging
 * it changes no score and the flag stays shown. */
/** What happened to the last write, and for a refused or unknown one the button to send it again (design
 * §10.1, PRD C3.8). LearnOps never resends by itself: the click asks the service, which queues a new
 * attempt and checks everything again. The page never calls Moodle. */
function WriteStatus({
  write,
  state,
  path,
  onSaved,
}: {
  write: WriteAttempt;
  state: string;
  path: string;
  onSaved: (message: string) => void;
}) {
  // The retry route sits under the course, beside the submissions: <course>/write-attempts/<id>/retry.
  const course = path.slice(0, path.indexOf("/submissions/"));
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<{ message: string; hint: string } | null>(null);

  async function retry() {
    setBusy(true);
    setFailure(null);
    try {
      await postJson(`${course}/write-attempts/${encodeURIComponent(write.attempt)}/retry`);
      setAsking(false);
      onSaved(strings.writeRetryDone);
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

  const waiting = state === "write_queued";
  const confirms = write.status === "unknown" && write.error_code === "needs_mentor_confirmation";
  return (
    <section aria-labelledby="write-title" className="write">
      <h3 id="write-title">{strings.writeTitle}</h3>
      <p className={write.status === "written" ? "pass" : "attention"}>
        {strings.writeStatuses[write.status] ?? write.status}
      </p>
      <p className="hint">
        {write.error_code !== null && (
          <>
            {strings.writeCode(write.error_code)}
            {" · "}
          </>
        )}
        {strings.writeAt(when(write.at))}
      </p>
      {confirms && <p>{strings.writeConfirmed}</p>}
      {waiting && <p>{strings.writeQueued}</p>}
      {write.retryable && (
        <>
          <div className="buttons">
            <button type="button" disabled={busy || asking} onClick={() => setAsking(true)}>
              {strings.writeRetryStart}
            </button>
          </div>
          {asking && (
            <div role="group" aria-labelledby="write-ask">
              <p id="write-ask">{strings.writeRetryText}</p>
              <div className="buttons">
                <button type="button" disabled={busy} onClick={() => void retry()}>
                  {busy ? strings.saving : strings.writeRetryConfirm}
                </button>
                <button type="button" disabled={busy} onClick={() => setAsking(false)}>
                  {strings.assignmentCancel}
                </button>
              </div>
            </div>
          )}
        </>
      )}
      {failure !== null && <Problem message={failure.message} hint={failure.hint} />}
    </section>
  );
}

function Similarity({
  flags,
  path,
  onSaved,
}: {
  flags: SimilarityFlag[];
  path: string;
  onSaved: (message: string) => void;
}) {
  // The flag route sits under the course, beside the submissions: <course>/flags/<flag>/acknowledge.
  const course = path.slice(0, path.indexOf("/submissions/"));
  return (
    <section aria-labelledby="similarity-title" className="similarity">
      <h3 id="similarity-title">{strings.similarityTitle}</h3>
      <p className="hint">{strings.similarityIntro}</p>
      <ul>
        {flags.map((flag) => (
          <FlagItem key={flag.flag} flag={flag} course={course} onSaved={onSaved} />
        ))}
      </ul>
    </section>
  );
}

type Where =
  | { shown: false }
  | { shown: true; loading: true }
  | { shown: true; loading: false; matches: FlagMatches }
  | { shown: true; loading: false; failure: { message: string; hint: string } };

/** Loads where a flagged pair matches, only when the mentor asks (the answer can be large). */
function useMatches(course: string, flag: string): Where & { toggle: () => void } {
  const [state, setState] = useState<Where>({ shown: false });
  function toggle() {
    if (state.shown) {
      setState({ shown: false });
      return;
    }
    setState({ shown: true, loading: true });
    getJson<FlagMatches>(`${course}/flags/${encodeURIComponent(flag)}/matches`)
      .then((matches) => setState({ shown: true, loading: false, matches }))
      .catch((error: unknown) =>
        setState({
          shown: true,
          loading: false,
          failure:
            error instanceof ApiError
              ? { message: error.message, hint: error.hint }
              : { message: strings.somethingWentWrong, hint: "" },
        }),
      );
  }
  return { ...state, toggle };
}

/** Files and line ranges only: the service never sends the other learner's text, and neither do we. */
function MatchList({ state, flag }: { state: Where; flag: SimilarityFlag }) {
  if (!state.shown) return null;
  if (state.loading) return <p className="hint">{strings.similarityLoading}</p>;
  if ("failure" in state)
    return <Problem message={state.failure.message} hint={state.failure.hint} />;
  const { matches } = state;
  if (!matches.available) return <p className="hint">{strings.similarityUnavailable}</p>;
  return (
    <div className="matches">
      {matches.sides.map((side) => (
        <div key={side.version}>
          <strong>
            {side.version === flag.other_version
              ? strings.similarityOtherSide(flag.other_learner)
              : strings.similarityThisSide}
          </strong>
          {side.files.length === 0 ? (
            <p className="hint">{strings.similarityNoLines}</p>
          ) : (
            <ul>
              {side.files.map((file) => (
                <li key={file.path}>
                  <code>
                    {matches.kind === "report" ? strings.similarityReportFile : file.path}
                  </code>
                  {": "}
                  {file.ranges.map(([from, to]) => strings.similarityLines(from, to)).join(", ")}
                </li>
              ))}
            </ul>
          )}
        </div>
      ))}
      {matches.truncated && <p className="hint">{strings.similarityMore}</p>}
    </div>
  );
}

function FlagItem({
  flag,
  course,
  onSaved,
}: {
  flag: SimilarityFlag;
  course: string;
  onSaved: (message: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<{ message: string; hint: string } | null>(null);

  async function acknowledge() {
    setBusy(true);
    setFailure(null);
    try {
      await postJson(`${course}/flags/${encodeURIComponent(flag.flag)}/acknowledge`);
      onSaved(strings.similarityDone);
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

  const open = flag.acknowledged_at === null;
  const where = useMatches(course, flag.flag);
  return (
    <li className={open ? "attention" : undefined}>
      {strings.similarityKinds[flag.kind] ?? flag.kind}
      {": "}
      {strings.similarityScore(flag.score, flag.threshold)}
      {" · "}
      <a href={submissionHref(flag.other_version)}>{strings.similarityOther(flag.other_learner)}</a>
      <br />
      <button
        type="button"
        aria-expanded={where.shown}
        aria-label={strings.similarityShowWhereLabel(flag.other_learner)}
        onClick={where.toggle}
      >
        {where.shown ? strings.similarityHideWhere : strings.similarityShowWhere}
      </button>
      {where.shown && <MatchList state={where} flag={flag} />}
      <br />
      {open ? (
        <button
          type="button"
          disabled={busy}
          aria-label={strings.similarityAcknowledgeLabel(flag.other_learner)}
          onClick={() => void acknowledge()}
        >
          {busy ? strings.saving : strings.similarityAcknowledge}
        </button>
      ) : (
        <small>{strings.similarityAcknowledged(when(flag.acknowledged_at ?? ""))}</small>
      )}
      {failure !== null && <Problem message={failure.message} hint={failure.hint} />}
    </li>
  );
}
