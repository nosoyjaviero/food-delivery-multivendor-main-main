"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError, clearToken, getToken, portalApi, PortalUser } from "@/lib/api";
import { useCurrency } from "@/lib/currency";

const links = [
  ["/dashboard", "Resumen"],
  ["/products", "Productos"],
  ["/offers", "Ofertas"],
  ["/orders", "Pedidos"],
  ["/riders", "Repartidores"],
  ["/settings", "Configuración"],
];

export default function PortalShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<PortalUser | null>(null);
  const [error, setError] = useState("");
  const { currency, rate, rateDate, rateIsStale, rateError, setCurrency } =
    useCurrency();

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    portalApi.session()
      .then((session) => setUser(session.user))
      .catch((caught) => {
        setError(caught instanceof ApiError ? caught.message : "No se pudo validar la sesión.");
        if (caught instanceof ApiError && caught.status === 401) {
          clearToken();
          router.replace("/login");
        }
      });
  }, [router]);

  function logout() {
    clearToken();
    router.replace("/login");
  }

  if (!user && !error) return <main className="auth-shell"><p>Cargando sesión…</p></main>;

  return (
    <div className="portal">
      <aside className="sidebar">
        <h2>Portal de negocio</h2>
        <nav className="nav">
          {links.map(([href, label]) => <Link key={href} href={href}>{label}</Link>)}
        </nav>
      </aside>
      <main className="main">
        <div className="topbar">
          <div>
            <h1>{user?.businessName ?? "Portal"}</h1>
            <span className="muted">{user?.name ?? ""}</span>
            <p className="rate-note" role={rateError ? "alert" : undefined}>
              {rateError ||
                (rate
                  ? `Tasa venta Hacienda: ₡${rate.toFixed(2)} por USD · ${rateDate ?? ""}${rateIsStale ? " · dato desactualizado" : ""}`
                  : "Cargando tipo de cambio oficial…")}
            </p>
          </div>
          <div className="topbar-actions">
            <label className="currency-control">
              Mostrar precios en
              <select
                value={currency}
                onChange={(event) => {
                  const selected = event.target.value;
                  if (selected === "CRC" || selected === "USD") {
                    setCurrency(selected);
                  }
                }}
              >
                <option value="CRC">Colones (CRC)</option>
                <option value="USD">Dólares (USD)</option>
              </select>
            </label>
            <button className="button secondary" onClick={logout}>Cerrar sesión</button>
          </div>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        {children}
      </main>
    </div>
  );
}
