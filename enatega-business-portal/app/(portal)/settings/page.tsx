"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  SettingsResponse,
  SettingsUpdate,
  portalApi,
} from "@/lib/api";

const empty: SettingsResponse = {
  settings: {
    businessName: "",
    mode: "SINGLE",
    deliveryZoneId: null,
    deliveryZoneName: "",
    deliverySettings: {},
    deliveryRate: "0",
  },
  zones: [],
};

export default function SettingsPage() {
  const [data, setData] = useState(empty);
  const [deliverySettingsText, setDeliverySettingsText] = useState("{}");
  const [deliveryRateText, setDeliveryRateText] = useState("0");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    portalApi.settings()
      .then((response) => {
        setData(response);
        setDeliverySettingsText(JSON.stringify(response.settings.deliverySettings ?? {}, null, 2));
        setDeliveryRateText(String(response.settings.deliveryRate ?? "0"));
      })
      .catch((caught) => setError(caught instanceof ApiError ? caught.message : "No se pudo cargar la configuración."));
  }, []);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const update: SettingsUpdate = {
        businessName: data.settings.businessName,
        deliveryZoneId: data.settings.deliveryZoneId,
        deliverySettings: JSON.parse(deliverySettingsText),
        deliveryRate: deliveryRateText,
      };
      if (data.settings.mode === "MULTI") {
        update.minimumOrder = data.settings.minimumOrder;
        update.deliveryTime = data.settings.deliveryTime;
        update.freeDelivery = data.settings.freeDelivery;
        update.isAvailable = data.settings.isAvailable;
      }
      const response = await portalApi.updateSettings(update);
      setData({ settings: response.settings, zones: data.zones });
      setDeliverySettingsText(JSON.stringify(response.settings.deliverySettings ?? {}, null, 2));
      setDeliveryRateText(String(response.settings.deliveryRate ?? "0"));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "No se pudo guardar la configuración.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Configuración de entrega</h2>
      <p className="muted">Los importes se guardan en colones (CRC). El selector superior cambia solo la moneda mostrada; no modifica los pedidos ni sus precios.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <form className="card form" onSubmit={submit}>
        <label>Nombre del negocio
          <input value={data.settings.businessName} onChange={(e) => setData({ ...data, settings: { ...data.settings, businessName: e.target.value } })} required />
        </label>
        <label>Modo
          <input value={data.settings.mode} readOnly />
        </label>
        <label>Zona de entrega
          <select value={data.settings.deliveryZoneId ?? ""} onChange={(e) => setData({ ...data, settings: { ...data.settings, deliveryZoneId: e.target.value ? Number(e.target.value) : null } })}>
            <option value="">Sin zona</option>
            {data.zones.map((zone) => <option key={zone.id} value={zone.id}>{zone.title}</option>)}
          </select>
        </label>
        <label>Tarifa de entrega (CRC)
          <input type="number" min="0" step="0.01" value={deliveryRateText} onChange={(e) => setDeliveryRateText(e.target.value)} required />
        </label>
        {data.settings.mode === "MULTI" && (
          <>
            <label>Pedido mínimo (CRC)
              <input type="number" min="0" step="0.01" value={data.settings.minimumOrder ?? ""} onChange={(e) => setData({ ...data, settings: { ...data.settings, minimumOrder: e.target.value } })} />
            </label>
            <label>Tiempo de entrega (minutos)
              <input type="number" min="5" max="240" value={data.settings.deliveryTime ?? 30} onChange={(e) => setData({ ...data, settings: { ...data.settings, deliveryTime: Number(e.target.value) } })} />
            </label>
            <label>Entrega gratis
              <select value={String(data.settings.freeDelivery ?? false)} onChange={(e) => setData({ ...data, settings: { ...data.settings, freeDelivery: e.target.value === "true" } })}>
                <option value="false">No</option>
                <option value="true">Sí</option>
              </select>
            </label>
            <label>Recibiendo pedidos
              <select value={String(data.settings.isAvailable ?? true)} onChange={(e) => setData({ ...data, settings: { ...data.settings, isAvailable: e.target.value === "true" } })}>
                <option value="true">Sí</option>
                <option value="false">No</option>
              </select>
            </label>
          </>
        )}
        <label>Configuración de entrega (JSON; tarifas en CRC)
          <textarea value={deliverySettingsText} onChange={(e) => setDeliverySettingsText(e.target.value)} rows={6} />
        </label>
        <button className="button" disabled={busy}>Guardar configuración</button>
      </form>
    </section>
  );
}
