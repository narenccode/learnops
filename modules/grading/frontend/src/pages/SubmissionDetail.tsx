import { getJson } from "../api";
import { strings } from "../strings";
import type {
  CheckResult,
  Criterion,
  EvidenceItem,
  Preview,
  SubmissionDetail as Detail,
} from "../types";
import { Problem } from "./Problem";
import { useLoad } from "./useLoad";

/** One submission: per criterion the draft, its evidence and checks, the decision, and at the bottom what
 * the write would send (design §6.1, PRD C3.4). Read only in this version. Every learner or model text is
 * rendered as React text, so markup in it is shown, never run (design §9.5). */
export function SubmissionDetail({ course, version }: { course: string; version: string }) {
  const state = useLoad(
    () =>
      getJson<Detail>(
        `courses/${encodeURIComponent(course)}/submissions/${encodeURIComponent(version)}`,
      ),
    [course, version],
  );
  return (
    <>
      <p>
        <a href="#/submissions">{strings.backToList}</a>
      </p>
      {state.status === "loading" && <p>{strings.loading}</p>}
      {state.status === "failed" && <Problem message={state.message} hint={state.hint} />}
      {state.status === "ready" && <Body detail={state.data} />}
    </>
  );
}

function when(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
}

function Body({ detail }: { detail: Detail }) {
  const set = detail.draft_set;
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
              <CriterionRow key={criterion.key} criterion={criterion} />
            ))}
          </tbody>
        </table>
      </section>
      <PreviewBox preview={detail.preview ?? null} />
    </article>
  );
}

function CriterionRow({ criterion }: { criterion: Criterion }) {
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
