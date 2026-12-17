"use client";

import { useEffect, useState } from "react";
import { ApiError, Order, portalApi } from "@/lib/api";
import { useCurrency } from "@/lib/currency";

const nextStatuses: Record<string, string[]> = {
  PENDING: ["CONFIRMED", "CANCELLED"],
  CONFIRMED: ["PREPARING", "CANCELLED"],
  PREPARING: ["READY_FOR_PICKUP", "CANCELLED"],
  READY_FOR_PICKUP: ["OUT_FOR_DELIVERY", "CANCELLED"],
  OUT_FOR_DELIVERY: ["DELIVERED", "CANCELLED"],
  DELIVERED: [],
  CANCELLED: [],
};

export default function OrdersPage() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { formatCurrency } = useCurrency();

  async function refresh() {
    setError("");
    try {
      setOrders(await portalApi.orders());
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "No se pudieron cargar los pedidos.");
    }
  }

  useEffect(() => { void refresh(); }, []);

  async function changeStatus(id: string, status: string) {
    setBusy(true);
    setError("");
    try {
      await portalApi.updateOrder(id, status);
      await refresh();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "No se pudo actualizar el pedido.");
    } finally {
      setBusy(false);
    }
  }

  async function assign(id: string) {
    setBusy(true);
    setError("");
    try {
      await portalApi.assignBestRider(id);
      await refresh();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "No se pudo asignar un repartidor.");
    } finally {
      setBusy(false);
    }
  }

  async function markPaid(id: string) {
    setBusy(true);
    setError("");
    try {
      await portalApi.updatePaymentStatus(id, "PAID");
      await refresh();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "No se pudo actualizar el pago.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Pedidos</h2>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="card table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Origen</th><th>Cliente</th><th>Email</th><th>Monto</th><th>Entrega</th><th>Propina</th><th>Impuestos</th><th>Recogida</th><th>Método de pago</th><th>Estado de pago</th><th>Dirección</th><th>Artículos</th><th>Instrucciones</th><th>Creado</th><th>Repartidor</th><th>Estado</th><th>Acciones</th></tr></thead>
          <tbody>
            {orders.map((order) => (
              <tr key={order.id}>
                <td>{order.id}</td><td>{order.source}</td><td>{order.customerName}</td><td>{order.customerEmail}</td>
                <td>{formatCurrency(order.amount, order.currency, order.exchangeRateToUsd)}</td>
                <td>{formatCurrency(order.deliveryCharges, order.currency, order.exchangeRateToUsd)}</td>
                <td>{formatCurrency(order.tipping, order.currency, order.exchangeRateToUsd)}</td>
                <td>{formatCurrency(order.taxationAmount, order.currency, order.exchangeRateToUsd)}</td>
                <td>{order.isPickedUp ? "Sí" : "No"}</td><td>{order.paymentMethod}</td><td>{order.paymentStatus}</td>
                <td>{typeof order.address === "string" ? order.address : JSON.stringify(order.address)}</td>
                <td>{typeof order.items === "string" ? order.items : JSON.stringify(order.items)}</td>
                <td>{order.instructions ?? "—"}</td><td>{order.createdAt}</td>
                <td>{typeof order.rider === "string" ? order.rider : order.rider ? JSON.stringify(order.rider) : "—"}</td>
                <td><span className="status">{order.status}</span></td>
                <td><div className="actions">
                  <select aria-label={`Estado del pedido ${order.id}`} defaultValue={order.status} disabled={busy} onChange={(e) => void changeStatus(order.id, e.target.value)}>
                    {[order.status, ...(nextStatuses[order.status] ?? [])].map((status) => <option key={status} value={status}>{status}</option>)}
                  </select>
                  <button className="button secondary" disabled={busy} onClick={() => void assign(order.id)}>Asignar mejor repartidor</button>
                  {order.paymentStatus === "PENDING" && <button className="button secondary" disabled={busy} onClick={() => void markPaid(order.id)}>Marcar pago recibido</button>}
                </div></td>
              </tr>
            ))}
            {!orders.length && <tr><td colSpan={18} className="muted">No hay pedidos.</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
  );
}
