import { API, getJson } from "../api";
import { fill, strings, when } from "../strings";
import type { Package } from "../types";
import { useLoad } from "./useLoad";
import { ValidationResult } from "./ValidationResult";

export function PackagePage({ id }: { id: string }) {
  const [state] = useLoad(
    () => getJson<Package>(`api/packages/${id}`),
    () => null,
  );
  return (
    <section aria-labelledby="package-title">
      <p>
        <a href="#/packages">{strings.backToPackages}</a>
      </p>
      {state.status === "loading" && <p role="status">{strings.loading}</p>}
      {state.status === "failed" && <p role="alert">{state.message}</p>}
      {state.status === "ready" && (
        <>
          <h2 id="package-title">{fill(strings.packageDetailsTitle, { slug: state.data.slug })}</h2>
          <p>
            {state.data.current === null
              ? strings.noVersion
              : `${fill(strings.versionNumber, { number: state.data.current.number })}. ${fill(
                  strings.savedAt,
                  { when: when(state.data.current.created_at) },
                )}`}
          </p>
          {state.data.current !== null && (
            <p className="actions">
              <a href={`#/packages/${state.data.id}/outline`}>{strings.openOutline}</a>
              <a href={`#/packages/${state.data.id}/builds`}>{strings.openBuilds}</a>
              <a href={`${API}api/packages/${state.data.id}/export`}>{strings.download}</a>
            </p>
          )}
          <p className="hint">{strings.outlineSoon}</p>
          {state.data.current !== null && <ValidationResult packageId={id} />}
        </>
      )}
    </section>
  );
}
