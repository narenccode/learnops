import { postJson } from "../api";
import { strings } from "../strings";
import type { LessonDetail } from "../types";
import { useAction } from "./useAction";

interface Props {
  lesson: LessonDetail;
  administrator: boolean;
  changed: () => void; // the page loads the lesson again
}

/** Approve, discard a waiting version, and (administrator only) process again (FR-V-11, C-09). */
export function Review({ lesson, administrator, changed }: Props) {
  const action = useAction();
  const ready = lesson.state === "ready";

  const call = (path: string, done: string) => async () => {
    if (await action.run(async () => (await postJson(`lessons/${lesson.id}/${path}`), done))) {
      changed();
    }
  };

  return (
    <section aria-labelledby="review-title">
      <h3 id="review-title">{strings.reviewTitle}</h3>
      <p>{lesson.review_state === "approved" ? strings.reviewApproved : strings.reviewDraft}</p>
      {lesson.has_pending && (
        <div className="failure">
          <strong>{strings.pendingTitle}</strong>
          <p>{strings.pendingExplain}</p>
        </div>
      )}
      <div className="actions">
        {ready && (lesson.review_state === "draft" || lesson.has_pending) && (
          <button
            type="button"
            disabled={action.busy}
            onClick={() => void call("approve", strings.approved)()}
          >
            {lesson.has_pending ? strings.approveNew : strings.approve}
          </button>
        )}
        {ready && lesson.has_pending && (
          <button
            type="button"
            disabled={action.busy}
            onClick={() => void call("discard-pending", strings.discarded)()}
          >
            {strings.discardNew}
          </button>
        )}
        {ready && administrator && (
          <button
            type="button"
            disabled={action.busy}
            onClick={() => {
              if (window.confirm(strings.reprocessConfirm)) {
                void call("reprocess", strings.reprocessQueued)();
              }
            }}
          >
            {action.busy ? strings.reprocessing : strings.reprocess}
          </button>
        )}
      </div>
      <p
        role={action.failed ? "alert" : "status"}
        aria-live="polite"
        className={action.failed ? "problem" : "note"}
      >
        {action.note}
      </p>
    </section>
  );
}
