"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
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

const statusLabels: Record<string, string> = {
  PENDING: "Pendiente",
  CONFIRMED: "Confirmado",
  PREPARING: "En preparación",
  READY_FOR_PICKUP: "Listo para retirar",
  OUT_FOR_DELIVERY: "En camino",
  DELIVERED: "Entregado",
  CANCELLED: "Cancelado",
};

const vehicleLabels = {
  bicycle: "Bicicleta",
  motorbike: "Moto",
  car: "Carro",
};

const filterOptions = [
  { value: "ALL", label: "Todos" },
  { value: "PENDING", label: "Pendientes" },
  { value: "PREPARING", label: "En cocina" },
  { value: "OUT_FOR_DELIVERY", label: "En camino" },
  { value: "DELIVERED", label: "Entregados" },
];

function displayDate(value: string) {
  const date = new Date(value);
  return Number.isFinite(date.getTime())
    ? date.toLocaleString("es-CR", { dateStyle: "medium", timeStyle: "short" })
    : "Fecha no disponible";
}

function unpack(value: unknown): unknown {
  if (typeof value !== "string") return value;
  try {
    return JSON.parse(value) as unknown;
  } catch {
    return value;
  }
}

function displayAddress(value: unknown) {
  const address = unpack(value);
  if (typeof address === "string") return address;
  if (!address || typeof address !== "object") return "Dirección no disponible";

  const record = address as Record<string, unknown>;
  for (const key of [
    "deliveryAddress",
    "formattedAddress",
    "address",
    "street",
    "description",
  ]) {
    if (typeof record[key] === "string" && record[key]) {
      return record[key] as string;
    }
  }
  return "Ubicación guardada en el pedido";
}

function displayOrderItems(value: unknown) {
  const items = unpack(value);
  if (!Array.isArray(items)) {
    return typeof items === "string" && items ? [items] : [];
  }

  return items.map((item: unknown) => {
    if (!item || typeof item !== "object") return String(item);
    const record = item as Record<string, unknown>;
    const nestedProduct =
      record.product && typeof record.product === "object"
        ? (record.product as Record<string, unknown>)
        : null;
    const title =
      (typeof record.title === "string" && record.title) ||
      (typeof record.name === "string" && record.name) ||
      (typeof nestedProduct?.title === "string" && nestedProduct.title) ||
      "Artículo";
    const quantity = Number(record.quantity ?? record.qty);
    const variation =
      typeof record.variation === "string"
        ? record.variation
        : record.variation && typeof record.variation === "object"
          ? String((record.variation as Record<string, unknown>).title ?? "")
          : "";
    return `${Number.isFinite(quantity) && quantity > 0 ? `${quantity} × ` : ""}${title}${variation ? ` · ${variation}` : ""}`;
  });
}

function statusTone(status: string) {
  if (status === "DELIVERED") return "delivered";
  if (status === "CANCELLED") return "cancelled";
  if (status === "OUT_FOR_DELIVERY") return "on-the-way";
  if (status === "PENDING") return "pending";
  return "processing";
}

export default function OrdersPage() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [error, setError] = useState("");
  const [needsPickupLocation, setNeedsPickupLocation] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState("ALL");
  const { formatCurrency } = useCurrency();

  async function refresh() {
    setError("");
    setNeedsPickupLocation(false);
    setLoading(true);
    try {
      setOrders(await portalApi.orders());
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "No se pudieron cargar los pedidos.",
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refresh();
  }, []);

  const visibleOrders = useMemo(
    () =>
      [...orders]
        .filter((order) => filter === "ALL" || order.status === filter)
        .sort(
          (left, right) =>
            new Date(right.createdAt).getTime() -
            new Date(left.createdAt).getTime(),
        ),
    [filter, orders],
  );

  const pendingCount = orders.filter((order) =>
    ["PENDING", "CONFIRMED", "PREPARING", "READY_FOR_PICKUP"].includes(
      order.status,
    ),
  ).length;
  const onTheWayCount = orders.filter(
    (order) => order.status === "OUT_FOR_DELIVERY",
  ).length;
  const deliveredCount = orders.filter(
    (order) => order.status === "DELIVERED",
  ).length;

  async function runOrderAction(
    action: () => Promise<unknown>,
    message: string,
  ) {
    setBusy(true);
    setError("");
    setNeedsPickupLocation(false);
    try {
      await action();
      await refresh();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : message);
      setNeedsPickupLocation(
        caught instanceof ApiError && caught.code === "PICKUP_LOCATION_REQUIRED",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="orders-page">
      <header className="orders-hero">
        <div>
          <span className="store-kicker">EL SERVICIO NO SE DETIENE</span>
          <h2>Pedidos de tu tienda</h2>
          <p>Revisa cada pedido y acompáñalo hasta la puerta del cliente.</p>
        </div>
        <button
          className="button secondary refresh-orders"
          disabled={loading}
          onClick={() => void refresh()}
        >
          <span aria-hidden="true">↻</span>
          {loading ? "Actualizando…" : "Actualizar"}
        </button>
      </header>

      {error && (
        <div className="error" role="alert">
          {error}{" "}
          {needsPickupLocation && <Link className="error-action" href="/settings#pickup-location">Configurar ubicación de recogida →</Link>}
        </div>
      )}

      <div className="order-overview">
        <article className="order-overview-card">
          <span className="overview-icon warm">◷</span>
          <div>
            <span>Por atender</span>
            <strong>{pendingCount}</strong>
          </div>
        </article>
        <article className="order-overview-card">
          <span className="overview-icon green">↗</span>
          <div>
            <span>En camino</span>
            <strong>{onTheWayCount}</strong>
          </div>
        </article>
        <article className="order-overview-card">
          <span className="overview-icon lilac">✓</span>
          <div>
            <span>Entregados</span>
            <strong>{deliveredCount}</strong>
          </div>
        </article>
      </div>

      <div className="orders-toolbar">
        <div>
          <span className="store-kicker">TU OPERACIÓN</span>
          <h3>Actividad reciente</h3>
        </div>
        <div className="order-filters" aria-label="Filtrar pedidos">
          {filterOptions.map((option) => (
            <button
              aria-pressed={filter === option.value}
              className={`order-filter${filter === option.value ? " active" : ""}`}
              key={option.value}
              onClick={() => setFilter(option.value)}
              type="button"
            >
              {option.label}
              {option.value === "ALL" && (
                <span className="filter-count">{orders.length}</span>
              )}
            </button>
          ))}
        </div>
      </div>

      {loading && !orders.length ? (
        <div className="order-card-list" aria-label="Cargando pedidos">
          {[0, 1, 2].map((item) => (
            <div className="order-skeleton" key={item} />
          ))}
        </div>
      ) : visibleOrders.length ? (
        <div className="order-card-list">
          {visibleOrders.map((order) => {
            const items = displayOrderItems(order.items);
            return (
              <article className="order-card" key={order.id}>
                <div className="order-card-main">
                  <div className="order-card-heading">
                    <div className="order-id-block">
                      <span className="order-icon" aria-hidden="true">
                        #
                      </span>
                      <div>
                        <span className="order-label">PEDIDO</span>
                        <h4 title={order.id}>#{order.id.slice(-8)}</h4>
                      </div>
                    </div>
                    <span
                      className={`order-status ${statusTone(order.status)}`}
                    >
                      <span className="status-dot" />
                      {statusLabels[order.status] ?? order.status}
                    </span>
                  </div>

                  <div className="order-card-customer">
                    <strong>{order.customerName || "Cliente"}</strong>
                    <span>
                      {order.customerEmail || "Sin correo registrado"}
                    </span>
                  </div>

                  <div className="order-card-summary">
                    <div>
                      <span>Recibido</span>
                      <strong>{displayDate(order.createdAt)}</strong>
                    </div>
                    <div>
                      <span>Pago</span>
                      <strong>
                        {order.paymentStatus === "PAID"
                          ? "Pagado"
                          : order.paymentStatus === "PENDING"
                            ? "Pendiente"
                            : order.paymentStatus || "—"}
                      </strong>
                    </div>
                    <div>
                      <span>Entrega</span>
                      <strong>
                        {order.isPickedUp ? "Retiro en tienda" : "A domicilio"}
                      </strong>
                    </div>
                    <div className="order-total">
                      <span>Total</span>
                      <strong>
                        {formatCurrency(
                          order.amount,
                          order.currency,
                          order.exchangeRateToUsd,
                        )}
                      </strong>
                    </div>
                  </div>

                  <details className="order-details">
                    <summary>Ver artículos y entrega</summary>
                    <div className="order-details-content">
                      <div>
                        <span className="order-label">ARTÍCULOS</span>
                        {items.length ? (
                          <ul>
                            {items.map((item, index) => (
                              <li key={`${order.id}-item-${index}`}>{item}</li>
                            ))}
                          </ul>
                        ) : (
                          <p>Sin detalle de artículos.</p>
                        )}
                      </div>
                      <div>
                        <span className="order-label">DIRECCIÓN</span>
                        <p>{displayAddress(order.address)}</p>
                      </div>
                      {order.instructions && (
                        <div>
                          <span className="order-label">INSTRUCCIONES</span>
                          <p>{order.instructions}</p>
                        </div>
                      )}
                      <div className="order-payment-breakdown">
                        <span>
                          Método: {order.paymentMethod || "No especificado"}
                        </span>
                        <span>
                          Entrega:{" "}
                          {formatCurrency(
                            order.deliveryCharges,
                            order.currency,
                            order.exchangeRateToUsd,
                          )}
                        </span>
                        {order.requestedVehicle && (
                          <span>
                            Vehículo solicitado: {vehicleLabels[order.requestedVehicle]}
                            {order.riderRate !== null && (
                              <> · Tarifa de reparto: {formatCurrency(
                                order.riderRate,
                                order.currency,
                                order.exchangeRateToUsd,
                              )} (pendiente de liquidación)</>
                            )}
                          </span>
                        )}
                        <span>
                          Propina:{" "}
                          {formatCurrency(
                            order.tipping,
                            order.currency,
                            order.exchangeRateToUsd,
                          )}
                        </span>
                      </div>
                    </div>
                  </details>

                  <div className="order-management">
                    <label className="order-status-control">
                      <span>Cambiar estado</span>
                      <select
                        aria-label={`Estado del pedido ${order.id}`}
                        disabled={busy}
                        onChange={(event) =>
                          void runOrderAction(
                            () =>
                              portalApi.updateOrder(
                                order.id,
                                event.target.value,
                              ),
                            "No se pudo actualizar el pedido.",
                          )
                        }
                        value={order.status}
                      >
                        {[
                          order.status,
                          ...(nextStatuses[order.status] ?? []),
                        ].map((status) => (
                          <option key={status} value={status}>
                            {statusLabels[status] ?? status}
                          </option>
                        ))}
                      </select>
                    </label>
                    <div className="order-actions">
                      {order.source === "single" &&
                        ["PENDING", "CONFIRMED", "PREPARING"].includes(order.status) && (
                        <button
                          className="button"
                          disabled={busy}
                          onClick={() =>
                            void runOrderAction(
                              () => portalApi.updateOrder(
                                order.id,
                                order.status === "PREPARING" ? "READY_FOR_PICKUP" : "PREPARING",
                              ),
                              "No se pudo actualizar el pedido.",
                            )
                          }
                        >
                          {order.status === "PREPARING" ? "Marcar listo" : "Empezar a preparar"}
                        </button>
                      )}
                      <button
                        className="button secondary"
                        disabled={busy || (order.source === "single" && (order.status !== "READY_FOR_PICKUP" || order.isPickedUp))}
                        onClick={() =>
                          void runOrderAction(
                            () => portalApi.assignBestRider(order.id),
                            "No se pudo asignar un repartidor.",
                          )
                        }
                      >
                        Asignar repartidor
                      </button>
                      {order.paymentStatus === "PENDING" && (
                        <button
                          className="button"
                          disabled={busy}
                          onClick={() =>
                            void runOrderAction(
                              () =>
                                portalApi.updatePaymentStatus(order.id, "PAID"),
                              "No se pudo actualizar el pago.",
                            )
                          }
                        >
                          Marcar pagado
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      ) : (
        <div className="catalog-empty card">
          <span aria-hidden="true">⌑</span>
          <h3>
            {orders.length
              ? "No hay pedidos en este filtro"
              : "Tu tienda está lista"}
          </h3>
          <p>
            {orders.length
              ? "Elige otro estado para ver más pedidos."
              : "Cuando llegue el primer pedido, podrás gestionarlo desde aquí."}
          </p>
        </div>
      )}
    </section>
  );
}
