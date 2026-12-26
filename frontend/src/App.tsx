import { useQuery } from "@tanstack/react-query";
import { useAuth } from "./auth";

type PlatformInfo = { name: string; environment: string; api_version: string; architecture: string };
type CurrentUser = { subject: string; username: string | null; email: string | null; roles: string[]; groups: string[] };

async function loadPlatformInfo(): Promise<PlatformInfo> {
  const response = await fetch("/api/v1/platform/info");
  if (!response.ok) throw new Error("Platform API is unavailable");
  return response.json();
}
async function loadCurrentUser(token: string): Promise<CurrentUser> {
  const response = await fetch("/api/v1/auth/me", { headers: { Authorization: `Bearer ${token}` } });
  if (!response.ok) throw new Error("Could not validate the signed-in user");
  return response.json();
}
export default function App() {
  const { user, loading, signIn, signOut } = useAuth();
  const { data, isLoading, isError } = useQuery({ queryKey: ["platform-info"], queryFn: loadPlatformInfo, retry: 1 });
  const token = user?.access_token;
  const identity = useQuery({
    queryKey: ["current-user", user?.profile.sub],
    queryFn: () => loadCurrentUser(token!),
    enabled: Boolean(token) && !user?.expired,
    retry: false,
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
          <div style={{display:"flex",alignItems:"center",gap:10,flexWrap:"wrap"}}>
            <div className="local-pill"><span /> Local environment</div>
            {loading ? <span className="muted">Checking session…</span> : user ? <>
              <span style={{fontSize:12,fontWeight:600}}>{identity.data?.username ?? user.profile.preferred_username ?? "Signed in"}</span>
              <button onClick={() => void signOut()}>Sign out</button>
            </> : <button onClick={() => void signIn()}>Sign in</button>}
          </div>
        </header>
        <section className="welcome">
          <div><span className="eyebrow light">REQSTUDIO FOUNDATION</span><h2>Engineering work, connected.</h2>
            <p>A common platform for requirements, architecture, verification and AI-assisted engineering workflows.</p></div>
          <div className="welcome-symbol">R</div>
        </section>
        {!loading && !user && <section className="details" style={{marginTop:18}}>
          <strong>Sign in to your ReqStudio workspace</strong>
          <p className="muted">Identity is managed by the local Keycloak service.</p>
          <button onClick={() => void signIn()}>Continue with ReqStudio</button>
        </section>}
        {user && identity.isError && <section className="details" style={{marginTop:18}}>
          <strong>Session validation failed.</strong><p className="muted">Sign out and sign in again.</p>
        </section>}
        <section className="section-heading"><div><span className="eyebrow">PLATFORM</span><h2>Foundation status</h2></div></section>
        <section className="cards">
          <article className="card"><div className="card-icon blue">API</div><h3>Platform API</h3><p>Backend service and health endpoints.</p><strong className={isError ? "bad" : "good"}>{isLoading ? "Checking…" : isError ? "Unavailable" : "Responding"}</strong></article>
          <article className="card"><div className="card-icon purple">IAM</div><h3>Identity & access</h3><p>OIDC sign-in, verified tokens and tenant-scoped role policy.</p><strong className="planned">{user ? "Signed in" : "Sign-in available"}</strong></article>
          <article className="card"><div className="card-icon green">MOD</div><h3>Modular architecture</h3><p>Initial modular-monolith application boundary.</p><strong className="planned">Foundation added</strong></article>
        </section>
        <section className="details"><div><span className="eyebrow">RUNTIME INFORMATION</span><h2>Platform connection</h2></div>
          {data ? <dl><div><dt>Platform</dt><dd>{data.name}</dd></div><div><dt>Environment</dt><dd>{data.environment}</dd></div><div><dt>API</dt><dd>{data.api_version}</dd></div><div><dt>Backend pattern</dt><dd>{data.architecture}</dd></div></dl> : <p className="muted">Waiting for the backend platform API.</p>}
        </section>
        <footer>ReqStudio · Core Platform Foundation · 0.1.0</footer>
      </main>
    </div>
  );
}
