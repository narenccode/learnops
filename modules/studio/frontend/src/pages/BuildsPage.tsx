import { useEffect, useState } from "react";

import { API, ApiError, getJson, postJson } from "../api";
import { fill, strings, when } from "../strings";
import type { Build, BuildList } from "../types";
import { useFocusBack } from "./useFocusBack";

// How often a waiting build is read again (UI-04: the mentor sees progress without reloading).
const POLL_MS = 3000;

const isWaiting = (build: Build) => build.state === "queued" || build.state === "running";

/** The builds known so far, newest first; a newer reading of a build replaces the older one. */
function merge(known: Build[], read: Build[]): Build[] {
  const byId = new Map([...known, ...read].map((build) => [build.id, build]));
  return [...byId.values()].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
}

const messageOf = (error: unknown) =>
  error instanceof ApiError ? error.message : strings.somethingWentWrong;

function status(build: Build): string {
  if (build.state === "queued") return strings.buildQueued;
  if (build.state === "running") return strings.buildRunning;
  if (build.state === "failed") return strings.buildFailed;
  if (build.restore_state === "passed") return strings.buildPassed;
  if (build.restore_state === "failed") {
    return fill(strings.buildRestoreFailed, { message: build.restore_message ?? "" });
  }
  return strings.buildUntested;
}

function BuildRow({ build }: { build: Build }) {
  const heading = `build-${build.id}`;
  return (
    <li>
      <h3 id={heading}>
        {fill(strings.buildHeading, { number: build.version, when: when(build.created_at) })}
      </h3>
      <p>{status(build)}</p>
      {build.messages.length > 0 && (
        <ul>
          {build.messages.map((message, index) => (
            <li key={index}>{message}</li>
          ))}
        </ul>
      )}
      {build.downloadable && (
        <p>
          <a href={`${API}api/builds/${build.id}/download`} aria-describedby={heading}>
            {fill(strings.buildDownload, { number: build.version })}
          </a>
        </p>
      )}
    </li>
  );
}

export function BuildsPage({ id }: { id: string }) {
  const path = `api/packages/${id}/builds`;
  const [builds, setBuilds] = useState<Build[] | null>(null);
  const [older, setOlder] = useState<string | null>(null);
  const [problem, setProblem] = useState("");
  const [asking, setAsking] = useState(false);
  const [round, setRound] = useState(0);
  const buildButton = useFocusBack(asking);

  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    getJson<BuildList>(path)
      .then((page) => {
        if (!live) return;
        setBuilds((known) => merge(known ?? [], page.builds));
        // Only the first reading sets the cursor: later ones must not rewind what was already paged.
        if (round === 0) setOlder(page.next_before);
        if (page.builds.some(isWaiting)) timer = setTimeout(() => setRound((n) => n + 1), POLL_MS);
      })
      .catch((error: unknown) => {
        if (live) setProblem(messageOf(error));
      });
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [path, round]);

  const run = (action: () => Promise<void>) => {
    setAsking(true);
    setProblem("");
    action()
      .catch((error: unknown) => setProblem(messageOf(error)))
      .finally(() => setAsking(false));
  };

  const build = () =>
    run(async () => {
      const made = await postJson<Build>(path, { mode: "full" });
      setBuilds((known) => merge(known ?? [], [made]));
      setRound((n) => n + 1); // start watching it
    });

  const showOlder = (before: string) =>
    run(async () => {
      const page = await getJson<BuildList>(`${path}?before=${before}`);
      setBuilds((known) => merge(known ?? [], page.builds));
      setOlder(page.next_before);
    });

  return (
    <section aria-labelledby="builds-title">
      <p>
        <a href={`#/packages/${id}`}>{strings.backToPackage}</a>
      </p>
      <h2 id="builds-title">{strings.buildsTitle}</h2>
      <p className="hint">{strings.buildsHelp}</p>
      <p className="actions">
        <button
          type="button"
          className="primary"
          ref={buildButton}
          onClick={build}
          disabled={asking}
        >
          {strings.buildNow}
        </button>
      </p>
      {problem !== "" && <p role="alert">{problem}</p>}
      {builds === null && problem === "" && <p role="status">{strings.loading}</p>}
      {builds !== null && builds.length === 0 && <p>{strings.buildsEmpty}</p>}
      {builds !== null && builds.length > 0 && (
        <ul className="builds" aria-live="polite">
          {builds.map((item) => (
            <BuildRow key={item.id} build={item} />
          ))}
        </ul>
      )}
      {older !== null && (
        <button type="button" onClick={() => showOlder(older)} disabled={asking}>
          {strings.buildsOlder}
        </button>
      )}
    </section>
  );
}
