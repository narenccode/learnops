import { useEffect } from "react";

import { LessonDetailPage } from "./pages/LessonDetailPage";
import { openPlacement, Placement } from "./pages/Placement";
import { PlayerPage } from "./pages/PlayerPage";
import { StatusList } from "./pages/StatusList";
import { UploadPage } from "./pages/UploadPage";
import { useRoute } from "./router";
import { strings } from "./strings";

export function App() {
  const route = useRoute();
  useEffect(() => void openPlacement(), []);
  return (
    <>
      <a className="skip-link" href="#content">
        {strings.skipToContent}
      </a>
      <header className="page-header">
        <h1>{strings.appName}</h1>
        <nav aria-label={strings.appName}>
          <a href="#/lessons" aria-current={route.page === "lessons" ? "page" : undefined}>
            {strings.navLessons}
          </a>
          <a href="#/upload" aria-current={route.page === "upload" ? "page" : undefined}>
            {strings.navUpload}
          </a>
        </nav>
      </header>
      <main id="content" className="page-main">
        {route.page === "lessons" && (
          <>
            <Placement />
            <StatusList />
          </>
        )}
        {route.page === "upload" && <UploadPage />}
        {route.page === "lesson" && <LessonDetailPage id={route.id} />}
        {route.page === "play" && <PlayerPage key={route.id} id={route.id} />}
        {route.page === "missing" && <p>{strings.notFound}</p>}
      </main>
    </>
  );
}
