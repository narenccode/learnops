import { readSession } from "./api";
import { Jobs } from "./pages/Jobs";
import { Problem } from "./pages/Problem";
import { SubmissionDetail } from "./pages/SubmissionDetail";
import { SubmissionList } from "./pages/SubmissionList";
import { useLoad } from "./pages/useLoad";
import { JOBS_HREF, useRoute } from "./router";
import { strings } from "./strings";

export function App() {
  const route = useRoute();
  // The course comes from the session the Moodle launch made, never from the address (design §6.1). A
  // learner is refused by the service ("not available in this version", EXT-07) and sees only that.
  const session = useLoad(readSession, []);
  return (
    <>
      <a className="skip-link" href="#content">
        {strings.skipToContent}
      </a>
      <header className="page-header">
        <h1>{strings.appName}</h1>
        {session.status === "ready" && (
          <>
            {session.data.course.title !== null && (
              <p className="course">{session.data.course.title}</p>
            )}
            <nav aria-label={strings.appName}>
              <a
                href="#/submissions"
                aria-current={
                  route.page === "submissions" || route.page === "submission" ? "page" : undefined
                }
              >
                {strings.navSubmissions}
              </a>
              <a href={JOBS_HREF} aria-current={route.page === "jobs" ? "page" : undefined}>
                {strings.navJobs}
              </a>
            </nav>
          </>
        )}
      </header>
      <main id="content" className="page-main">
        {session.status === "loading" && <p>{strings.loading}</p>}
        {session.status === "failed" && <Problem message={session.message} hint={session.hint} />}
        {session.status === "ready" && route.page === "submissions" && (
          <SubmissionList course={session.data.course.id} page={route.number} />
        )}
        {session.status === "ready" && route.page === "submission" && (
          <SubmissionDetail course={session.data.course.id} version={route.version} />
        )}
        {session.status === "ready" && route.page === "jobs" && (
          <Jobs course={session.data.course.id} />
        )}
        {session.status === "ready" && route.page === "missing" && <p>{strings.notFound}</p>}
      </main>
    </>
  );
}
