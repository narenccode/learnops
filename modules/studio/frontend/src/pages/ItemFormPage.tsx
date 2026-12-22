import { useEffect, useRef, useState } from "react";

import { ApiError, getJson, postJson, putText } from "../api";
import { askBeforeLeaving } from "../router";
import { fill, strings } from "../strings";
import type { ActivityBody, Rendered, Saved } from "../types";
import { Preview } from "./ItemPreview";
import { useLoad } from "./useLoad";
import { useFocusBack } from "./useFocusBack";

// The service refuses a longer text with a 413; stopping it here saves a request that cannot work.
const LIMIT_BYTES = 1024 * 1024;

function bytes(text: string): number {
  return new TextEncoder().encode(text).length;
}

function Form({ item }: { item: ActivityBody }) {
  const [text, setText] = useState(item.body);
  const [stored, setStored] = useState(item.body);
  // The version this text builds on. A real change moves it to the new version; "no change" keeps it.
  const [base, setBase] = useState(item.version);
  const [tab, setTab] = useState<"write" | "preview">("write");
  const [busy, setBusy] = useState(false);
  const saveButton = useFocusBack(busy);
  const [notice, setNotice] = useState("");
  const [failure, setFailure] = useState<{ code: string; message: string } | null>(null);
  const [rendered, setRendered] = useState<Rendered | null>(null);
  const [previewFailure, setPreviewFailure] = useState("");
  // Which preview request is the newest; an older answer that arrives late is ignored.
  const newest = useRef(0);

  const dirty = text !== stored;
  const tooLong = bytes(text) > LIMIT_BYTES;
  const conflicted = failure?.code === "version_conflict";
  const path = `api/packages/${item.package_id}/activities/${encodeURIComponent(item.idnumber)}`;

  // A page left with unsaved changes loses them: the browser asks first.
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    // `beforeunload` only covers closing or reloading the tab; a link or Back inside Studio asks here.
    askBeforeLeaving(() => window.confirm(strings.leaveAsk));
    return () => {
      window.removeEventListener("beforeunload", warn);
      askBeforeLeaving(null);
    };
  }, [dirty]);

  async function save() {
    setBusy(true);
    setNotice("");
    setFailure(null);
    try {
      const saved = await putText<Saved>(`${path}?base=${base}`, text);
      setStored(text);
      if (saved.changed) {
        setBase(saved.version.number);
        setNotice(fill(strings.savedVersion, { number: saved.version.number }));
      } else {
        setNotice(strings.savedSame);
      }
    } catch (error) {
      setFailure(
        error instanceof ApiError
          ? { code: error.code, message: error.message }
          : { code: "error", message: strings.somethingWentWrong },
      );
    } finally {
      setBusy(false);
    }
  }

  async function showPreview() {
    setTab("preview");
    setPreviewFailure("");
    setRendered(null);
    newest.current += 1;
    const mine = newest.current;
    try {
      // `null` for an assignment without points: the service checks the marking table only for a graded one.
      const answer = await postJson<Rendered>("api/render", {
        text,
        assignment_points: item.type === "assignment" ? item.points : null,
      });
      if (mine === newest.current) setRendered(answer);
    } catch (error) {
      if (mine === newest.current) {
        setPreviewFailure(error instanceof ApiError ? error.message : strings.somethingWentWrong);
      }
    }
  }

  return (
    <>
      <h2>{fill(strings.itemTitle, { title: item.title })}</h2>
      <p className="hint">
        {fill(strings.itemWhere, {
          number: item.section.number,
          title: item.section.title,
          type: item.type,
          id: item.idnumber,
        })}
      </p>
      {!item.has_body ? (
        <p role="alert" className="failure">
          {strings.noBody}
        </p>
      ) : (
        <>
          <div className="actions" role="group" aria-label={strings.tabsLabel}>
            <button type="button" aria-pressed={tab === "write"} onClick={() => setTab("write")}>
              {strings.tabWrite}
            </button>
            <button
              type="button"
              aria-pressed={tab === "preview"}
              onClick={() => void showPreview()}
            >
              {strings.tabPreview}
            </button>
          </div>
          {tab === "write" ? (
            <>
              <label htmlFor="item-text">{strings.itemTextLabel}</label>
              <p id="item-help" className="hint">
                {strings.itemTextHelp}
              </p>
              <textarea
                id="item-text"
                className="item-text"
                aria-describedby="item-help"
                value={text}
                onChange={(event) => {
                  newest.current += 1; // a preview of the old text is out of date
                  setText(event.target.value);
                }}
              />
            </>
          ) : (
            <Preview rendered={rendered} failure={previewFailure} />
          )}
          {dirty && <p className="hint">{strings.unsaved}</p>}
          {tooLong && (
            <p role="alert" className="failure">
              {fill(strings.tooLong, { limit: LIMIT_BYTES / 1024 })}
            </p>
          )}
          <p className="actions">
            <button
              type="button"
              className="primary"
              ref={saveButton}
              onClick={() => void save()}
              disabled={busy || tooLong || conflicted}
            >
              {busy ? strings.saving : strings.save}
            </button>
          </p>
          <div role="status">{notice}</div>
          {failure !== null && (
            <div role="alert" className="failure">
              <p>{failure.message}</p>
              {conflicted && (
                <p>
                  {strings.conflictReload}{" "}
                  <button type="button" onClick={() => window.location.reload()}>
                    {strings.reload}
                  </button>
                </p>
              )}
            </div>
          )}
        </>
      )}
    </>
  );
}

export function ItemFormPage({ id, idnumber }: { id: string; idnumber: string }) {
  const [state] = useLoad(
    () => getJson<ActivityBody>(`api/packages/${id}/activities/${encodeURIComponent(idnumber)}`),
    () => null,
  );
  return (
    <section aria-labelledby="item-heading">
      <p>
        <a href={`#/packages/${id}/outline`}>{strings.backToOutline}</a>
      </p>
      {state.status === "loading" && <p role="status">{strings.loading}</p>}
      {state.status === "failed" && <p role="alert">{state.message}</p>}
      {state.status === "ready" && <Form item={state.data} />}
    </section>
  );
}
