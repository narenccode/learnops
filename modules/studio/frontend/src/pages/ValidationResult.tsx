import { getJson } from "../api";
import { fill, strings } from "../strings";
import type { Finding, Outline, Validation, ValidationOutcome } from "../types";
import { useLoad } from "./useLoad";

const AGAIN_MS = 2000;

const waiting = (found: Validation) => found.state === "queued" || found.state === "running";

/** The findings by activity, the ones about no single activity first. */
function byItem(findings: Finding[]): [string, Finding[]][] {
  const groups = new Map<string, Finding[]>();
  for (const finding of findings) {
    const name = finding.idnumber ?? "";
    groups.set(name, [...(groups.get(name) ?? []), finding]);
  }
  return [...groups].sort(([a], [b]) => a.localeCompare(b));
}

/** The kinds of activity whose text the edit form can change. */
const WITH_TEXT = new Set(["page", "assignment", "label"]);

/** A link to the edit form for each group of problems that names an activity with text. A finding's
 * `idnumber` can also name a week or nothing in the outline, so only the outline says what can be edited.
 * Without the outline the problems are listed just the same, only without links. */
function useEditable(packageId: string, wanted: boolean): Map<string, string> {
  const [state] = useLoad(
    () =>
      wanted
        ? getJson<Outline>(`api/packages/${packageId}/outline`)
        : Promise.resolve<Outline | null>(null),
    () => null,
  );
  if (state.status !== "ready" || state.data === null) return new Map();
  const activities = state.data.sections.flatMap((section) => section.activities);
  return new Map(activities.filter((a) => WITH_TEXT.has(a.type)).map((a) => [a.idnumber, a.title]));
}

function Outcome({ packageId, result }: { packageId: string; result: ValidationOutcome }) {
  const found = [...result.errors, ...result.findings];
  const notChecked = [...result.not_checked, ...result.rules_not_checked];
  const editable = useEditable(
    packageId,
    found.some((finding) => Boolean(finding.idnumber)),
  );
  return (
    <>
      <p>
        {found.length === 0
          ? strings.checkPassed
          : fill(strings.checkFound, { count: found.length })}
      </p>
      {byItem(found).map(([name, list]) => (
        <div key={name}>
          <h4 id={`check-item-${name}`}>{name === "" ? strings.checkWholePackage : name}</h4>
          {editable.has(name) && (
            <p>
              <a href={`#/packages/${packageId}/activities/${encodeURIComponent(name)}`}>
                {fill(strings.editActivity, { title: editable.get(name) ?? name })}
              </a>
            </p>
          )}
          <ul aria-labelledby={`check-item-${name}`}>
            {list.map((finding, index) => (
              <li key={index}>
                {fill(strings.checkItem, {
                  severity:
                    finding.severity === "warning" ? strings.checkWarning : strings.checkError,
                  message: finding.message,
                  hint: finding.fix_hint,
                })}
              </li>
            ))}
          </ul>
        </div>
      ))}
      {!result.rules_ran && <p>{strings.checkRulesNotRun}</p>}
      {notChecked.length > 0 && (
        // Folded, because a clean package still has many of these; the count stays visible.
        <details>
          <summary>{fill(strings.checkNotChecked, { count: notChecked.length })}</summary>
          <ul>
            {notChecked.map((finding, index) => (
              <li key={index}>{finding.message}</li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}

/** What the worker found in the newest saved version (FR-S-03). Asks again while it is still waiting. */
export function ValidationResult({ packageId }: { packageId: string }) {
  const [state] = useLoad(
    () => getJson<Validation>(`api/packages/${packageId}/validation`),
    (found) => (waiting(found) ? AGAIN_MS : null),
  );
  return (
    <section aria-labelledby="check-title">
      <h3 id="check-title">{strings.checkTitle}</h3>
      {state.status === "loading" && <p role="status">{strings.loading}</p>}
      {state.status === "failed" && <p role="alert">{state.message}</p>}
      {state.status === "ready" && waiting(state.data) && (
        <p role="status">{strings.checkWaiting}</p>
      )}
      {state.status === "ready" && state.data.state === "failed" && (
        <>
          <p>{strings.checkFailed}</p>
          <ul>
            {state.data.result?.messages?.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
        </>
      )}
      {state.status === "ready" && state.data.state === "done" && state.data.result !== null && (
        <Outcome packageId={packageId} result={state.data.result as ValidationOutcome} />
      )}
    </section>
  );
}
