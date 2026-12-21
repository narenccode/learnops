import { useRef, useState, type FormEvent } from "react";

import { ApiError, postFile } from "../api";
import { fill, strings } from "../strings";
import type { Imported, ImportKind } from "../types";

const KINDS: Record<ImportKind, string> = {
  not_imported: strings.importKindNotImported,
  protected: strings.importKindProtected,
  warning: strings.importKindWarning,
  problem: strings.importKindProblem,
};

/** What came in, and everything that did not, before the mentor goes on to the package. */
function Result({ result }: { result: Imported }) {
  return (
    <div>
      <p role="status">
        {fill(strings.importDone, {
          name: result.package.slug,
          sections: result.sections,
          activities: result.activities,
        })}
      </p>
      {!result.ok && <p>{strings.importHasProblems}</p>}
      {result.report.length > 0 && (
        <ul>
          {result.report.map((item, index) => (
            <li key={index}>
              {fill(strings.importItem, {
                kind: KINDS[item.kind],
                place: item.place,
                message: item.message,
              })}
            </li>
          ))}
        </ul>
      )}
      <p>
        <a href={`#/packages/${result.package.id}`}>{strings.importOpen}</a>
      </p>
    </div>
  );
}

/** Makes a new package from a Moodle backup (FR-S-08). The service reads it and says what it left out. */
export function ImportForm({ onImported }: { onImported: () => void }) {
  const [name, setName] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const [problem, setProblem] = useState("");
  const [sending, setSending] = useState(false);
  const [result, setResult] = useState<Imported | null>(null);

  const send = (event: FormEvent) => {
    event.preventDefault();
    const chosen = file.current?.files?.[0];
    if (chosen === undefined) {
      setProblem(strings.importMissing);
      return;
    }
    setProblem("");
    setResult(null);
    setSending(true);
    const slug = name.trim() === "" ? "" : `?slug=${encodeURIComponent(name.trim())}`;
    postFile<Imported>(`api/imports${slug}`, chosen, "application/octet-stream")
      .then((made) => {
        setResult(made);
        onImported();
      })
      .catch((error: unknown) => {
        setProblem(error instanceof ApiError ? error.message : strings.somethingWentWrong);
      })
      .finally(() => setSending(false));
  };

  return (
    <form onSubmit={send} aria-labelledby="import-title">
      <h3 id="import-title">{strings.importTitle}</h3>
      <p className="hint" id="import-help">
        {strings.importHelp}
      </p>
      <label htmlFor="import-name">{strings.importName}</label>
      <input
        id="import-name"
        type="text"
        value={name}
        onChange={(event) => setName(event.target.value)}
        aria-describedby="import-help"
        autoCapitalize="none"
      />
      <label htmlFor="import-file">{strings.importFile}</label>
      <input id="import-file" type="file" accept=".mbz" ref={file} />
      {problem !== "" && <p role="alert">{problem}</p>}
      {sending && <p role="status">{strings.importing}</p>}
      <p className="actions">
        <button type="submit" disabled={sending}>
          {strings.importButton}
        </button>
      </p>
      {result !== null && <Result result={result} />}
    </form>
  );
}
