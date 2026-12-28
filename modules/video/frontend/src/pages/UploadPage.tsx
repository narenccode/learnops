import { useRef, useState, type DragEvent, type FormEvent } from "react";

import { ApiError, getJson, postJson } from "../api";
import { fill, strings } from "../strings";
import type { Lesson, NewLesson } from "../types";
import { upload } from "../tus";
import { loadChunkBytes } from "./uploadSettings";
import { pickDropped } from "./dropFiles";

const ENDPOINT = "../uploads/";
const ROLES = ["main", "camera", "screen"] as const;
type Role = (typeof ROLES)[number];
/** The lecture goes up last: the processing job starts when it is finished, so the camera and screen files must already
 * be there for the job to find them (FR-V-02). */
export const UPLOAD_ORDER = ["camera", "screen", "main"] as const;

export interface Form {
  moduleNumber: string;
  moduleTitle: string;
  lessonNumber: string;
  lessonTitle: string;
}

/** What is wrong with the form, as words, or null when it can be sent. */
export function problem(form: Form, main: File | undefined): string | null {
  const whole = (text: string) => /^\d{1,2}$/.test(text.trim()) && Number(text) >= 1;
  if (main === undefined) return strings.chooseVideo;
  if (!whole(form.moduleNumber) || !whole(form.lessonNumber)) return strings.fixNumbers;
  if (form.moduleTitle.trim() === "" || form.lessonTitle.trim() === "") return strings.fixTitles;
  return null;
}

export function UploadPage() {
  const [form, setForm] = useState<Form>({
    moduleNumber: "",
    moduleTitle: "",
    lessonNumber: "",
    lessonTitle: "",
  });
  const [files, setFiles] = useState<Partial<Record<Role, File>>>({});
  const [message, setMessage] = useState("");
  const [progress, setProgress] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<NewLesson | null>(null);
  const stop = useRef<AbortController | null>(null);

  const text = (key: keyof Form) => ({
    value: form[key],
    onChange: (event: { target: { value: string } }) =>
      setForm({ ...form, [key]: event.target.value }),
  });

  async function submit(event: FormEvent) {
    event.preventDefault();
    const wrong = problem(form, files.main);
    if (wrong !== null) {
      setMessage(wrong);
      return;
    }
    setMessage("");
    setBusy(true);
    stop.current = new AbortController();
    try {
      // The lesson is created (or found again, when the same upload is resumed) before any file goes up.
      const chunkBytes = await loadChunkBytes();
      const lesson = await createOrFind(form);
      for (const role of UPLOAD_ORDER) {
        const file = files[role];
        if (file === undefined) continue;
        await upload({
          endpoint: ENDPOINT,
          file,
          metadata: { lesson: lesson.id, role, filename: file.name, filetype: file.type },
          chunkBytes,
          signal: stop.current.signal,
          onProgress: (sent, total) =>
            setProgress(
              fill(strings.uploading, {
                name: file.name,
                percent: Math.floor((sent / total) * 100),
              }),
            ),
        });
      }
      setProgress("");
      setDone(lesson);
    } catch (error) {
      setProgress("");
      if (stop.current.signal.aborted) setMessage(strings.uploadStopped);
      else
        setMessage(error instanceof Error && error.message ? error.message : strings.uploadFailed);
    } finally {
      setBusy(false);
    }
  }

  const label = (role: Role) =>
    role === "main"
      ? strings.fieldMain
      : role === "camera"
        ? strings.fieldCamera
        : strings.fieldScreen;

  return (
    <section aria-labelledby="upload-title">
      <h2 id="upload-title">{strings.uploadTitle}</h2>
      <p>{strings.uploadIntro}</p>
      <form onSubmit={(event) => void submit(event)} noValidate>
        <label>
          {strings.fieldModuleNumber}
          <input inputMode="numeric" autoComplete="off" {...text("moduleNumber")} />
        </label>
        <label>
          {strings.fieldModuleTitle}
          <input autoComplete="off" {...text("moduleTitle")} />
        </label>
        <label>
          {strings.fieldLessonNumber}
          <input inputMode="numeric" autoComplete="off" {...text("lessonNumber")} />
        </label>
        <label>
          {strings.fieldLessonTitle}
          <input autoComplete="off" {...text("lessonTitle")} />
        </label>
        {ROLES.map((role) => (
          <FileBox
            key={role}
            id={`file-${role}`}
            role={role}
            label={label(role)}
            file={files[role]}
            disabled={busy}
            onFile={(picked) => setFiles((now) => ({ ...now, [role]: picked }))}
          />
        ))}
        <p role="alert" className="problem">
          {message}
        </p>
        <p role="status" aria-live="polite">
          {progress}
        </p>
        <button type="submit" disabled={busy}>
          {strings.startUpload}
        </button>
      </form>
      {done !== null && (
        <p role="status">
          {strings.uploadDone} <a href={`#/lessons/${done.id}`}>{strings.openLesson}</a>
        </p>
      )}
    </section>
  );
}

interface FileBoxProps {
  id: string;
  role: Role;
  label: string;
  file: File | undefined;
  disabled: boolean;
  onFile: (file: File) => void;
}

/** One file box: the file chooser (kept for the keyboard and for screen readers) inside a box a file can be dropped on. */
function FileBox({ id, role, label, file, disabled, onFile }: FileBoxProps) {
  const [over, setOver] = useState(false);
  const [error, setError] = useState("");

  function take(files: ArrayLike<File> | null | undefined) {
    const picked = pickDropped(files, role);
    if (picked.file) {
      setError("");
      onFile(picked.file);
    } else setError(picked.error ?? "");
  }

  // The browser would otherwise open a dropped file and leave the page, so every drag over the box is taken over.
  const allow = (event: DragEvent) => {
    event.preventDefault();
    if (!disabled) setOver(true);
  };

  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div
        data-testid="drop-zone"
        className={over ? "drop-zone dragging" : "drop-zone"}
        onDragEnter={allow}
        onDragOver={allow}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false);
        }}
        onDrop={(event) => {
          event.preventDefault();
          setOver(false);
          if (!disabled) take(event.dataTransfer.files);
        }}
      >
        <p className="hint">{strings.dropHint}</p>
        <input
          id={id}
          type="file"
          disabled={disabled}
          accept={role === "main" ? ".mp4,.mov,.mkv,.webm,video/*" : ".mp4,video/mp4"}
          onChange={(event) => {
            if (event.target.files?.length) take(event.target.files);
          }}
        />
        <p role="status" aria-live="polite">
          {file ? fill(strings.chosenFile, { name: file.name }) : ""}
        </p>
        <p role="alert" className="problem">
          {error}
        </p>
      </div>
    </div>
  );
}

const key = (form: Form) =>
  `learnops-lesson:${Number(form.moduleNumber)}:${Number(form.lessonNumber)}`;

const two = (text: string) => String(Number(text)).padStart(2, "0");

/** After a lost answer: the one lesson of this form that is still waiting for its file, or null. It is
 * matched by the title and by the two numbers at the start of its folder names (the default folder layout);
 * anything but exactly one match is left to the person, with the service's own message. */
async function findWaiting(form: Form): Promise<NewLesson | null> {
  const list = await getJson<{ lessons: Lesson[] }>("lessons");
  const title = form.lessonTitle.trim().split(/\s+/).join(" ");
  const moduleName = two(form.moduleNumber);
  const lessonName = two(form.lessonNumber);
  const same = list.lessons.filter((item) => {
    const [mod, les] = item.lesson.split("/");
    return (
      item.state === "uploading" &&
      item.title === title &&
      mod?.startsWith(`${moduleName}-`) === true &&
      les?.startsWith(`${lessonName}-`) === true
    );
  });
  const only = same.length === 1 ? same[0] : undefined;
  return only === undefined ? null : { id: only.id, lesson: only.lesson };
}

/** Makes the lesson. When a reload brings the same form back, the lesson made by the first try is used again
 * (its id was kept here), so a half-sent file resumes instead of the form failing with "lesson exists". */
export async function createOrFind(
  form: Form,
  store: Pick<Storage, "getItem" | "setItem"> = localStorage,
): Promise<NewLesson> {
  try {
    const made = await postJson<NewLesson>("lessons", {
      module_number: Number(form.moduleNumber),
      module_title: form.moduleTitle.trim(),
      lesson_number: Number(form.lessonNumber),
      lesson_title: form.lessonTitle.trim(),
    });
    store.setItem(key(form), JSON.stringify(made));
    return made;
  } catch (error) {
    if (error instanceof ApiError && error.code === "lesson_exists") {
      const kept = store.getItem(key(form));
      if (kept !== null) return JSON.parse(kept) as NewLesson;
      // The answer to the first try was lost, so no id was kept: find the lesson in the list.
      const found = await findWaiting(form);
      if (found !== null) {
        store.setItem(key(form), JSON.stringify(found));
        return found;
      }
    }
    throw error;
  }
}
