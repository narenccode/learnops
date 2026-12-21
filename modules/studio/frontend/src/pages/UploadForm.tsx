import { useRef, useState, type FormEvent } from "react";

import { ApiError, postFile } from "../api";
import { strings } from "../strings";
import type { Package } from "../types";

/** Makes a new package from a zip (FR-S-02). The service checks the name, the size and the contents. */
export function UploadForm() {
  const [name, setName] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const [problem, setProblem] = useState("");
  const [sending, setSending] = useState(false);

  const upload = (event: FormEvent) => {
    event.preventDefault();
    const chosen = file.current?.files?.[0];
    if (name.trim() === "" || chosen === undefined) {
      setProblem(strings.uploadMissing);
      return;
    }
    setProblem("");
    setSending(true);
    postFile<Package>(
      `api/packages?slug=${encodeURIComponent(name.trim())}`,
      chosen,
      "application/zip",
    )
      .then((made) => {
        window.location.hash = `#/packages/${made.id}`;
      })
      .catch((error: unknown) => {
        setProblem(error instanceof ApiError ? error.message : strings.somethingWentWrong);
        setSending(false);
      });
  };

  return (
    <form onSubmit={upload} aria-labelledby="upload-title">
      <h3 id="upload-title">{strings.uploadTitle}</h3>
      <p className="hint" id="upload-help">
        {strings.uploadHelp}
      </p>
      <label htmlFor="upload-name">{strings.uploadName}</label>
      <input
        id="upload-name"
        type="text"
        value={name}
        onChange={(event) => setName(event.target.value)}
        aria-describedby="upload-help"
        autoCapitalize="none"
      />
      <label htmlFor="upload-file">{strings.uploadFile}</label>
      <input id="upload-file" type="file" accept=".zip,application/zip" ref={file} />
      {problem !== "" && <p role="alert">{problem}</p>}
      {sending && <p role="status">{strings.uploading}</p>}
      <p className="actions">
        <button type="submit" disabled={sending}>
          {strings.uploadButton}
        </button>
      </p>
    </form>
  );
}
