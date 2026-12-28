import type { Finding, Item, Run, Unchecked } from "./api";
import { strings } from "./strings";

function place(item: Item): string {
  const parts = [
    item.section === null ? "" : `${strings.section} ${item.section}`,
    item.title ?? item.idnumber ?? "",
  ];
  return parts.filter(Boolean).join(" · ");
}

function Findings({ title, list }: { title: string; list: Finding[] }) {
  if (list.length === 0) return null;
  return (
    <section>
      <h3>
        {title} ({list.length})
      </h3>
      <ul className="findings">
        {list.map((finding, index) => (
          <li key={index} className={finding.severity}>
            <strong>{finding.rule}</strong> {finding.message}
            {place(finding.item) && (
              <p>
                {strings.where}: {place(finding.item)}
              </p>
            )}
            {finding.fix_hint && (
              <p>
                {strings.fix}: {finding.fix_hint}
              </p>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

// Folded and grouped by rule, so a long list does not bury the errors.
function NotChecked({ list }: { list: Unchecked[] }) {
  if (list.length === 0) return null;
  const rules = [...new Set(list.map((entry) => entry.rule))];
  return (
    <details>
      <summary>
        {strings.notChecked} ({list.length})
      </summary>
      <p>{strings.notCheckedHelp}</p>
      {rules.map((rule) => (
        <section key={rule}>
          <h4>{rule}</h4>
          <ul>
            {list
              .filter((entry) => entry.rule === rule)
              .map((entry, index) => (
                <li key={index}>
                  {entry.reason}
                  {place(entry.item) && ` (${place(entry.item)})`}
                </li>
              ))}
          </ul>
        </section>
      ))}
    </details>
  );
}

export function Report({ run }: { run: Run }) {
  const findings = run.results?.findings ?? [];
  return (
    <article aria-live="polite">
      <h2>{run.name}</h2>
      <p className="status">{strings[run.status]}</p>
      {(run.status === "queued" || run.status === "running") && <p>{strings.waiting}</p>}
      {run.status === "failed" && <p role="alert">{run.results?.error}</p>}
      {run.status === "succeeded" && (
        <>
          {run.summary && (
            <p className="counts">
              <span className="error">
                {strings.errors}: {run.summary.errors}
              </span>
              <span className="warning">
                {strings.warnings}: {run.summary.warnings}
              </span>
              <span>
                {strings.notChecked}: {run.summary.not_checked}
              </span>
            </p>
          )}
          {findings.length === 0 && <p>{strings.noFindings}</p>}
          <Findings title={strings.errors} list={findings.filter((f) => f.severity === "error")} />
          <Findings
            title={strings.warnings}
            list={findings.filter((f) => f.severity === "warning")}
          />
          <NotChecked list={run.results?.not_checked ?? []} />
        </>
      )}
    </article>
  );
}
