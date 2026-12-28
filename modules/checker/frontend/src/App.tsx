import { type FormEvent, useCallback, useEffect, useState } from "react";

import { get, type Run, type Session, upload } from "./api";
import { Report } from "./Report";
import { strings } from "./strings";

const POLL_MS = 2000;

export function App({ pollMs = POLL_MS }: { pollMs?: number }) {
  const [session, setSession] = useState<Session | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  const fail = useCallback((error: unknown) => {
    setProblem(error instanceof Error ? error.message : strings.somethingWentWrong);
  }, []);

  const loadRuns = useCallback(
    () => get<{ runs: Run[] }>("runs").then((found) => setRuns(found.runs)),
    [],
  );

  useEffect(() => {
    get<Session>("session").then(setSession).then(loadRuns).catch(fail);
  }, [fail, loadRuns]);

  // Reads the chosen run, and reads it again until the worker has ended it (PRD UI-04).
  useEffect(() => {
    if (selected === null) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const read = async () => {
      try {
        const found = await get<Run>(`runs/${encodeURIComponent(selected)}`);
        if (stopped) return;
        setRun(found);
        if (found.status === "queued" || found.status === "running") {
          timer = setTimeout(read, pollMs);
        } else {
          await loadRuns();
        }
      } catch (error) {
        if (!stopped) fail(error);
      }
    };
    void read();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [selected, pollMs, fail, loadRuns]);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (session === null) return;
    const input = event.currentTarget.elements.namedItem("backup") as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) {
      setProblem(strings.chooseFile);
      return;
    }
    setProblem("");
    setBusy(true);
    try {
      const { id } = await upload(file, session.csrf_token);
      setSelected(id);
      await loadRuns();
    } catch (error) {
      fail(error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <a className="skip-link" href="#content">
        {strings.skip}
      </a>
      <header className="page-header">
        <h1>{strings.appName}</h1>
        {session?.course.title && (
          <p>
            {strings.course}: {session.course.title}
          </p>
        )}
      </header>
      <main className="page-main" id="content">
        {problem && <p role="alert">{problem}</p>}
        {session && (
          <>
            <form onSubmit={submit}>
              <h2>{strings.uploadHeading}</h2>
              <p>{strings.uploadHelp}</p>
              <label htmlFor="backup">{strings.fileLabel}</label>
              <input id="backup" name="backup" type="file" accept=".mbz" />
              <button type="submit" disabled={busy}>
                {busy ? strings.uploading : strings.upload}
              </button>
            </form>
            {run && run.id === selected && <Report run={run} />}
            <section>
              <h2>{strings.historyHeading}</h2>
              {runs.length === 0 && <p>{strings.noRuns}</p>}
              <ul>
                {runs.map((entry) => (
                  <li key={entry.id}>
                    <button type="button" onClick={() => setSelected(entry.id)}>
                      {strings.show} {entry.name}
                    </button>{" "}
                    {strings[entry.status]} · {new Date(entry.created_at).toLocaleString()}
                  </li>
                ))}
              </ul>
            </section>
          </>
        )}
      </main>
    </>
  );
}
