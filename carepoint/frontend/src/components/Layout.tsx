import type { ReactNode } from "react";
import { useAuth } from "../auth";

export function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  return (
    <>
      <a href="#main" className="skip-link">Skip to content</a>
      <header className="topbar">
        <a href="#/" className="brand">CarePoint</a>
        {user && (
          <div className="who">
            <span>{user.full_name} <span className="role-badge">{user.role}</span></span>
            <button type="button" className="btn secondary" onClick={logout}>Sign out</button>
          </div>
        )}
      </header>
      <main id="main" tabIndex={-1}>{children}</main>
      <footer className="footer">Demo with synthetic data. Not for clinical use.</footer>
    </>
  );
}
