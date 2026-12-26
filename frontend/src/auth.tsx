import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { User, UserManager, WebStorageStateStore } from "oidc-client-ts";

const authority = import.meta.env.VITE_OIDC_AUTHORITY ?? "http://localhost:8081/realms/reqstudio";
const manager = new UserManager({
  authority,
  client_id: "reqstudio-web",
  redirect_uri: window.location.origin,
  post_logout_redirect_uri: window.location.origin,
  response_type: "code",
  scope: "openid profile email",
  userStore: new WebStorageStateStore({ store: window.localStorage }),
  loadUserInfo: true,
  automaticSilentRenew: false,
});

type AuthContextValue = { user: User | null; loading: boolean; signIn: () => Promise<void>; signOut: () => Promise<void> };
const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true;
    async function initialize() {
      try {
        const query = new URLSearchParams(window.location.search);
        if (query.has("code") && query.has("state")) {
          const callbackUser = await manager.signinRedirectCallback();
          if (active) setUser(callbackUser);
          window.history.replaceState({}, document.title, window.location.pathname);
        } else {
          const saved = await manager.getUser();
          if (active) setUser(saved && !saved.expired ? saved : null);
        }
      } catch (error) {
        console.error("OIDC callback failed", error);
        if (active) setUser(null);
      } finally {
        if (active) setLoading(false);
      }
    }
    void initialize();
    return () => { active = false; };
  }, []);
  const signIn = useCallback(() => manager.signinRedirect(), []);
  const signOut = useCallback(() => manager.signoutRedirect(), []);
  const value = useMemo(() => ({ user, loading, signIn, signOut }), [user, loading, signIn, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
