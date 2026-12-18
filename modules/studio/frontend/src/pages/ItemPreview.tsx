import { fill, strings } from "../strings";
import type { Rendered } from "../types";

// The neutral look of the preview (design 4.2): plain text on white, nothing from the pages around it.
const FRAME_STYLE =
  "<style>body{font:16px/1.5 system-ui,sans-serif;color:#1f2430;margin:0.75rem}table{border-collapse:collapse}" +
  "td,th{border:1px solid #c9ced8;padding:0.3rem}img{max-width:100%}</style>";

/** The cleaned HTML of the text in the box, in a frame that runs no script and reaches nothing around it. */
export function Preview({ rendered, failure }: { rendered: Rendered | null; failure: string }) {
  if (failure !== "") {
    return (
      <p role="alert" className="failure">
        {failure}
      </p>
    );
  }
  if (rendered === null) return <p role="status">{strings.previewing}</p>;
  return (
    <div>
      <p className="hint">{strings.previewUnsaved}</p>
      {rendered.problems.length > 0 && (
        <div role="alert" className="failure">
          <ul>
            {rendered.problems.map((problem, index) => (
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
      {rendered.removed.length > 0 && (
        <p className="hint">{fill(strings.removedNote, { names: rendered.removed.join(", ") })}</p>
      )}
      {rendered.html === "" ? (
        <p className="hint">{strings.previewNoBody}</p>
      ) : (
        <iframe
          className="preview-frame"
          title={strings.tabPreview}
          sandbox=""
          srcDoc={FRAME_STYLE + rendered.html}
        />
      )}
    </div>
  );
}
