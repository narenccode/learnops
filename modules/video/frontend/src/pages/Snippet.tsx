import { useState } from "react";

import { getJson } from "../api";
import { strings } from "../strings";
import type { LessonDetail } from "../types";
import { useAction } from "./useAction";

/** The relative path and the HTML to paste into a Moodle Page; only for an approved lesson (FR-V-13, C-09). */
export function Snippet({ lesson }: { lesson: LessonDetail }) {
  const action = useAction();
  const [html, setHtml] = useState("");

  if (lesson.review_state !== "approved") return <p>{strings.snippetNeedsApproval}</p>;

  async function copy() {
    await action.run(async () => {
      const made = await getJson<{ path: string; html: string }>(`lessons/${lesson.id}/snippet`);
      setHtml(made.html);
      try {
        await navigator.clipboard.writeText(made.html);
        return strings.snippetCopied;
      } catch {
        return strings.snippetShow; // no clipboard permission: the text is shown to copy by hand
      }
    });
  }

  return (
    <div>
      <button type="button" disabled={action.busy} onClick={() => void copy()}>
        {strings.snippetCopy}
      </button>
      <p
        role={action.failed ? "alert" : "status"}
        aria-live="polite"
        className={action.failed ? "problem" : "note"}
      >
        {action.note}
      </p>
      {html !== "" && (
        <textarea
          readOnly
          rows={7}
          value={html}
          aria-label={strings.snippetTitle}
          onFocus={(e) => e.target.select()}
        />
      )}
    </div>
  );
}
