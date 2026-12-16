import { strings } from "./strings";

export function App() {
  return (
    <>
      <a className="skip-link" href="#content">
        {strings.skipToContent}
      </a>
      <header className="page-header">
        <h1>{strings.appName}</h1>
      </header>
      <main id="content" className="page-main">
        <p>{strings.intro}</p>
      </main>
    </>
  );
}
