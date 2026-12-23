import { useState, type FormEvent } from "react";
import { ApiError } from "../api";
import { useAuth } from "../auth";
import { ErrorNote } from "../components/ErrorNote";

export function Login() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setError(null);
    try { await login(email.trim(), password); }
    catch (err) { setError(err instanceof ApiError ? err.message : "Sign in failed."); }
    finally { setBusy(false); }
  };

  return (
    <section className="card narrow">
      <h1>Sign in to CarePoint</h1>
      <form onSubmit={submit} className="stack">
        <label>Email
          <input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </label>
        <label>Password
          <input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        <ErrorNote message={error} />
        <button type="submit" className="btn" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      </form>
      {import.meta.env.DEV && (
        <p className="muted small">Demo accounts (dev only): anita@, rao@, admin@carepoint.test, password CarePoint-demo-1!</p>
      )}
    </section>
  );
}
