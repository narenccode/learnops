import { Fragment, useEffect, useRef } from "react";

import { BuildsPage } from "./pages/BuildsPage";
import { ItemFormPage } from "./pages/ItemFormPage";
import { OutlinePage } from "./pages/OutlinePage";
import { PackageList } from "./pages/PackageList";
import { PackagePage } from "./pages/PackagePage";
import { WeekPreviewPage } from "./pages/WeekPreviewPage";
import { useRoute, type Route } from "./router";
import { strings } from "./strings";

// What the browser tab says for each page, so that pages can be told apart (UI-03).
const PAGE_NAMES: Record<Route["page"], string> = {
  packages: strings.packagesTitle,
  package: strings.columnPackage,
  outline: strings.outlineTitle,
  builds: strings.buildsTitle,
  week: strings.pageWeek,
  activity: strings.pageActivity,
  missing: strings.pageMissing,
};

export function App() {
  const route = useRoute();
  const content = useRef<HTMLElement>(null);
  // The link that was followed is gone with the old page: start the keyboard at the new one (UI-03).
  const address = JSON.stringify(route);
  const shown = useRef(address);
  useEffect(() => {
    if (shown.current !== address) content.current?.focus();
    shown.current = address;
  }, [address]);
  useEffect(() => {
    document.title = `${PAGE_NAMES[route.page]}, ${strings.appName}`;
  }, [route.page]);
  return (
    <>
      {/* The address after # names the page, so following the link would leave it: move focus instead. */}
      <a
        className="skip-link"
        href="#content"
        onClick={(event) => {
          event.preventDefault();
          content.current?.focus();
        }}
      >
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
      <main id="content" className="page-main" ref={content} tabIndex={-1}>
        {/* A page loads its data once, so a new address must make a new page, not reuse the last one. */}
        <Fragment key={address}>
          {route.page === "packages" && <PackageList />}
          {route.page === "package" && <PackagePage id={route.id} />}
          {route.page === "outline" && <OutlinePage id={route.id} />}
          {route.page === "builds" && <BuildsPage id={route.id} />}
          {route.page === "week" && <WeekPreviewPage id={route.id} week={route.week} />}
          {route.page === "activity" && <ItemFormPage id={route.id} idnumber={route.idnumber} />}
          {route.page === "missing" && <p>{strings.notFound}</p>}
        </Fragment>
      </main>
    </>
  );
}
