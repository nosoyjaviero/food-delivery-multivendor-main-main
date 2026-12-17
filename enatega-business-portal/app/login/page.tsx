"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ApiError, portalApi, saveToken } from "@/lib/api";

type GoogleApi = {
  accounts: {
    id: {
      initialize(options: {
        client_id: string;
        callback: (response: { credential?: string }) => void;
      }): void;
      prompt(): void;
    };
  };
};

declare global {
  interface Window {
    google?: GoogleApi;
  }
}

export default function LoginPage() {
  const router = useRouter();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const googleClientId = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID;

  useEffect(() => {
    if (!googleClientId || document.querySelector("#google-identity")) return;
    const script = document.createElement("script");
    script.id = "google-identity";
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    document.head.appendChild(script);
  }, [googleClientId]);

  async function completeLogin(result: Awaited<ReturnType<typeof portalApi.login>>) {
    saveToken(result.token);
    router.push("/dashboard");
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await completeLogin(await portalApi.login(identifier, password));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "No se pudo iniciar sesión.");
    } finally {
      setBusy(false);
    }
  }

  function googleLogin() {
    setError("");
    if (!googleClientId || !window.google) {
      setError("Google Identity Services no está disponible.");
      return;
    }
    setBusy(true);
    window.google.accounts.id.initialize({
      client_id: googleClientId,
      callback: async ({ credential }) => {
        try {
          if (!credential) throw new ApiError("Google no devolvió una credencial.", 0);
          await completeLogin(await portalApi.google(credential));
        } catch (caught) {
          setError(caught instanceof ApiError ? caught.message : "No se pudo iniciar sesión con Google.");
        } finally {
          setBusy(false);
        }
      },
    });
    window.google.accounts.id.prompt();
  }

  return (
    <main className="auth-shell">
      <section className="auth-card">
        <h1>Iniciar sesión</h1>
        <p className="muted">Accede al portal de tu negocio.</p>
        {error && <p className="error" role="alert">{error}</p>}
        <form className="form" onSubmit={submit}>
          <label>
            Correo electrónico o usuario
            <input value={identifier} onChange={(e) => setIdentifier(e.target.value)} required />
          </label>
          <label>
            Contraseña
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </label>
          <button className="button" disabled={busy}>Entrar</button>
        </form>
        {googleClientId && (
          <button className="button secondary" style={{ width: "100%", marginTop: 12 }} onClick={googleLogin} disabled={busy}>
            Continuar con Google
          </button>
        )}
        <div className="auth-links">
          <span>¿Primera vez?</span>
          <Link href="/register">Registrar negocio</Link>
        </div>
      </section>
    </main>
  );
}
