import { getJson } from "../api";
import { fill, strings } from "../strings";
import type { ActivityPreview, Preview } from "../types";
import { useLoad } from "./useLoad";

// The neutral look of the preview (design 4.2): plain text on white, nothing from the pages around it.
const FRAME_STYLE =
  "<style>body{font:16px/1.5 system-ui,sans-serif;color:#1f2430;margin:0.75rem}table{border-collapse:collapse}" +
  "td,th{border:1px solid #c9ced8;padding:0.3rem}img{max-width:100%}</style>";

/** The cleaned HTML in a frame that runs no script and has no access to the pages around it: the service
 * already cleans it, and the frame is a second wall in case a packaged page is not what it seems. */
function Frame({ item }: { item: ActivityPreview }) {
  return (
    <iframe
      className="preview-frame"
      title={fill(strings.previewFrameTitle, { title: item.title })}
      sandbox=""
      srcDoc={FRAME_STYLE + item.html}
    />
  );
}

function Activity({ item }: { item: ActivityPreview }) {
  return (
    <article aria-labelledby={`preview-${item.idnumber}`}>
      <h3 id={`preview-${item.idnumber}`}>
        {item.title} <small>({item.type})</small>
      </h3>
      {item.problems.length > 0 && (
        <div role="alert" className="failure">
          <p>
            <strong>{fill(strings.problemsHeading, { title: item.title })}</strong>
          </p>
          <ul>
            {item.problems.map((problem, index) => (
              <li key={`${problem.code}-${index}`}>
                {problem.row === null
                  ? fill(strings.problemPlain, { message: problem.message, hint: problem.fix_hint })
                  : fill(strings.problemRow, {
                      row: problem.row,
                      message: problem.message,
                      hint: problem.fix_hint,
                    })}
              </li>
            ))}
          </ul>
        </div>
      )}
      {item.removed.length > 0 && (
        <p className="hint">{fill(strings.removedNote, { names: item.removed.join(", ") })}</p>
      )}
      {item.html === "" ? <p className="hint">{strings.previewNoBody}</p> : <Frame item={item} />}
    </article>
  );
}

export function WeekPreviewPage({ id, week }: { id: string; week: number }) {
  const [state] = useLoad(
    () => getJson<Preview>(`api/packages/${id}/preview/${week}`),
    () => null,
  );
  return (
    <section aria-labelledby="preview-title">
      <p>
        <a href={`#/packages/${id}/outline`}>{strings.backToOutline}</a>
      </p>
      {state.status === "loading" && <p role="status">{strings.loading}</p>}
      {state.status === "failed" && <p role="alert">{state.message}</p>}
      {state.status === "ready" && (
        <>
          <h2 id="preview-title">
            {fill(strings.previewTitle, {
              number: state.data.section.number,
              title: state.data.section.title,
            })}
          </h2>
          <p className="hint">{strings.previewApprox}</p>
          {state.data.activities.length === 0 ? (
            <p>{strings.previewEmpty}</p>
          ) : (
            state.data.activities.map((item) => <Activity key={item.idnumber} item={item} />)
          )}
        </>
      )}
    </section>
  );
}
