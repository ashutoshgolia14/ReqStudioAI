import { useQuery } from "@tanstack/react-query";

type PlatformInfo = {
  name: string;
  environment: string;
  api_version: string;
  architecture: string;
};

async function loadPlatformInfo(): Promise<PlatformInfo> {
  const response = await fetch("/api/v1/platform/info");
  if (!response.ok) throw new Error("Platform API is unavailable");
  return response.json();
}

export default function App() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["platform-info"],
    queryFn: loadPlatformInfo,
    retry: 1,
  });

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark">R</span> ReqStudio</div>
        <div className="nav-label">WORKSPACE</div>
        <a className="nav-item active">Overview</a>
        <a className="nav-item disabled">Organizations <small>Next phase</small></a>
        <a className="nav-item disabled">Projects <small>Next phase</small></a>
        <div className="sidebar-bottom">Core Platform · Foundation</div>
      </aside>
      <main className="main">
        <header className="topbar">
          <div><span className="eyebrow">CORE PLATFORM</span><h1>Workspace overview</h1></div>
          <div className="local-pill"><span /> Local environment</div>
        </header>
        <section className="welcome">
          <div>
            <span className="eyebrow light">REQSTUDIO FOUNDATION</span>
            <h2>Engineering work, connected.</h2>
            <p>A common platform for requirements, architecture, verification and AI-assisted engineering workflows.</p>
          </div>
          <div className="welcome-symbol">R</div>
        </section>
        <section className="section-heading"><div><span className="eyebrow">PLATFORM</span><h2>Foundation status</h2></div></section>
        <section className="cards">
          <article className="card"><div className="card-icon blue">API</div><h3>Platform API</h3><p>Backend service and health endpoints.</p><strong className={isError ? "bad" : "good"}>{isLoading ? "Checking…" : isError ? "Unavailable" : "Responding"}</strong></article>
          <article className="card"><div className="card-icon purple">CFG</div><h3>Configuration</h3><p>Deployment settings are separated from future tenant configuration.</p><strong className="planned">Foundation added</strong></article>
          <article className="card"><div className="card-icon green">MOD</div><h3>Modular architecture</h3><p>Initial modular-monolith application boundary.</p><strong className="planned">Foundation added</strong></article>
        </section>
        <section className="details">
          <div><span className="eyebrow">RUNTIME INFORMATION</span><h2>Platform connection</h2></div>
          {data ? <dl><div><dt>Platform</dt><dd>{data.name}</dd></div><div><dt>Environment</dt><dd>{data.environment}</dd></div><div><dt>API</dt><dd>{data.api_version}</dd></div><div><dt>Backend pattern</dt><dd>{data.architecture}</dd></div></dl> : <p className="muted">Waiting for the backend platform API.</p>}
        </section>
        <footer>ReqStudio · Core Platform Foundation · 0.1.0</footer>
      </main>
    </div>
  );
}