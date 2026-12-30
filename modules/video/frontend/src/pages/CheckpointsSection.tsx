import { API, ApiError, getJson, patchJson, postJson } from "../api";
import { strings } from "../strings";
import type { Checkpoint, CheckpointQuestion } from "../types";
import { CheckpointCards, type CheckpointActions } from "./CheckpointCards";
import { useAction } from "./useAction";
import { useLoad } from "./useLoad";

interface Cards {
  checkpoints: Checkpoint[];
  download: boolean;
}

/** The cards, or `null` when the feature is off (the routes do not exist: 404) or the answer is not
 * a list of cards, so a page of an older service shows nothing instead of a broken section. */
async function loadCards(lessonId: string): Promise<Cards | null> {
  try {
    const answer = await getJson<Partial<Cards>>(`lessons/${lessonId}/checkpoints`);
    return Array.isArray(answer.checkpoints)
      ? { checkpoints: answer.checkpoints, download: answer.download === true }
      : null;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404 && error.code === "error") return null;
    throw error;
  }
}

/** The checkpoint questions of one approved lesson (FR-V-14, design 15.2 and 15.5): draft, review,
 * edit and approve, then download. Shown only when the service has the feature on. */
export function CheckpointsSection({ lessonId }: { lessonId: string }) {
  const [state, refresh] = useLoad(
    () => loadCards(lessonId),
    () => null,
  );
  const queued = useAction();
  const base = `lessons/${lessonId}/checkpoints`;

  // The heading and the wrapper belong to this component: with the feature off (or while the answer
  // is not known yet) nothing at all is drawn, so no empty heading is left on the page.
  if (state.status === "loading") return null;
  if (state.status === "failed") return <p role="alert">{state.message}</p>;
  if (state.data === null) return null;

  const actions: CheckpointActions = {
    draft: async (chapter) => {
      await queued.run(async () => {
        await postJson(`${base}/draft`, chapter === null ? undefined : { chapter });
        return strings.checkpointsQueued;
      });
    },
    save: async (chapter: number, questions: CheckpointQuestion[]) => {
      await patchJson(`${base}/${chapter}`, { questions });
      refresh();
    },
    approve: async (chapter) => {
      await postJson(`${base}/approve`, chapter === null ? undefined : { chapter });
      refresh();
    },
    downloadHref: `${API}${base}/download`,
  };

  return (
    <section aria-labelledby="checkpoints-title">
      <h3 id="checkpoints-title">{strings.checkpointsTitle}</h3>
      <CheckpointCards checkpoints={state.data.checkpoints} actions={actions} />
      <p role={queued.failed ? "alert" : "status"} aria-live="polite">
        {queued.note}
      </p>
      <p>
        <button type="button" onClick={refresh}>
          {strings.checkpointsRefresh}
        </button>
      </p>
    </section>
  );
}
