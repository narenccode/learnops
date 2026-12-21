import { getJson } from "../api";
import { fill, strings, when } from "../strings";
import type { Package } from "../types";
import { ImportForm } from "./ImportForm";
import { UploadForm } from "./UploadForm";
import { useLoad } from "./useLoad";

export function PackageList() {
  const [state, refresh] = useLoad(
    () => getJson<{ packages: Package[] }>("api/packages"),
    () => null,
  );
  return (
    <section aria-labelledby="packages-title">
      <h2 id="packages-title">{strings.packagesTitle}</h2>
      {state.status === "loading" && <p role="status">{strings.loading}</p>}
      {state.status === "failed" && <p role="alert">{state.message}</p>}
      {state.status === "ready" &&
        (state.data.packages.length === 0 ? (
          <p>{strings.packagesEmpty}</p>
        ) : (
          <div className="table-wrap">
            <table className="packages">
              <thead>
                <tr>
                  <th scope="col">{strings.columnPackage}</th>
                  <th scope="col">{strings.columnVersion}</th>
                  <th scope="col">{strings.columnSaved}</th>
                  <th scope="col">{strings.columnActions}</th>
                </tr>
              </thead>
              <tbody>
                {state.data.packages.map((item) => (
                  <tr key={item.id}>
                    <th scope="row">{item.slug}</th>
                    <td>
                      {item.current === null
                        ? strings.noVersion
                        : fill(strings.versionNumber, { number: item.current.number })}
                    </td>
                    <td>{item.current === null ? "" : when(item.current.created_at)}</td>
                    <td className="actions">
                      <a href={`#/packages/${item.id}`} aria-label={`${strings.open} ${item.slug}`}>
                        {strings.open}
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      {state.status === "ready" && <UploadForm />}
      {state.status === "ready" && <ImportForm onImported={refresh} />}
    </section>
  );
}
