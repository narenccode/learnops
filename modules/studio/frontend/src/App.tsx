import { BuildsPage } from "./pages/BuildsPage";
import { ItemFormPage } from "./pages/ItemFormPage";
import { OutlinePage } from "./pages/OutlinePage";
import { PackageList } from "./pages/PackageList";
import { PackagePage } from "./pages/PackagePage";
import { WeekPreviewPage } from "./pages/WeekPreviewPage";
import { useRoute } from "./router";
import { strings } from "./strings";

export function App() {
  const route = useRoute();
  return (
    <>
      <a className="skip-link" href="#content">
        {strings.skipToContent}
      </a>
      <header className="page-header">
        <h1>{strings.appName}</h1>
        <nav aria-label={strings.appName}>
          <a href="#/packages" aria-current={route.page === "packages" ? "page" : undefined}>
            {strings.navPackages}
          </a>
        </nav>
      </header>
      <main id="content" className="page-main">
        {route.page === "packages" && <PackageList />}
        {route.page === "package" && <PackagePage id={route.id} />}
        {route.page === "outline" && <OutlinePage id={route.id} />}
        {route.page === "builds" && <BuildsPage id={route.id} />}
        {route.page === "week" && <WeekPreviewPage id={route.id} week={route.week} />}
        {route.page === "activity" && <ItemFormPage id={route.id} idnumber={route.idnumber} />}
        {route.page === "missing" && <p>{strings.notFound}</p>}
      </main>
    </>
  );
}
