import { useEffect, useRef, useState, type FormEvent } from "react";

import { ApiError, getJson, postFile } from "../api";
import { fill, strings } from "../strings";
import type { Imported, ImportJob, ImportKind, ImportQueued } from "../types";
import { useFocusBack } from "./useFocusBack";

// How often a waiting import is read again (UI-04), and how many readings in a row may fail before the
// page says so and stops.
const POLL_MS = 3000;
const POLL_TRIES = 5;

const messageOf = (error: unknown) =>
  error instanceof ApiError ? error.message : strings.somethingWentWrong;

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
  const [jobId, setJobId] = useState("");
  const [state, setState] = useState<ImportJob["state"]>("queued");
  const [result, setResult] = useState<Imported | null>(null);
  const busy = sending || jobId !== "";
  const button = useFocusBack(busy);
  // The list is read again when an import ends; the latest callback, without restarting the polling.
  const imported = useRef(onImported);
  useEffect(() => {
    imported.current = onImported;
  });

  useEffect(() => {
    if (jobId === "") return;
    let live = true;
    let failures = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const read = () => {
      getJson<ImportJob>(`api/imports/${jobId}`)
        .then((job) => {
          if (!live) return;
          failures = 0;
          if (job.state === "done" && job.result !== null) {
            setResult(job.result);
            setJobId("");
            imported.current();
          } else if (job.state === "failed") {
            setProblem(job.messages.join(" "));
            setJobId("");
          } else {
            setState(job.state);
            timer = setTimeout(read, POLL_MS);
          }
        })
        .catch((error: unknown) => {
          if (!live) return;
          failures += 1;
          if (failures < POLL_TRIES) {
            timer = setTimeout(read, POLL_MS);
          } else {
            setProblem(messageOf(error));
            setJobId("");
          }
        });
    };
    read();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [jobId]);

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
    postFile<ImportQueued>(`api/imports${slug}`, chosen, "application/octet-stream")
      .then((queued) => {
        setState("queued");
        setJobId(queued.id);
      })
      .catch((error: unknown) => setProblem(messageOf(error)))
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
      {busy && (
        <p role="status">
          {sending
            ? strings.importing
            : state === "running"
              ? strings.importRunning
              : strings.importQueued}
        </p>
      )}
      <p className="actions">
        <button type="submit" disabled={busy} ref={button}>
          {strings.importButton}
        </button>
      </p>
      {result !== null && <Result result={result} />}
    </form>
  );
}
