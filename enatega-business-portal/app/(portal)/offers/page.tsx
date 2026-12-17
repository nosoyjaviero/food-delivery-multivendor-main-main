"use client";

import CrudPage from "@/components/CrudPage";
import { portalApi } from "@/lib/api";

export default function OffersPage() {
  return (
    <CrudPage
      title="Ofertas"
      fields={[
        { name: "title", label: "Título" },
        { name: "variationId", label: "ID variación" },
        { name: "section", label: "Sección" },
        { name: "discountType", label: "Tipo de descuento" },
        { name: "discountValue", label: "Descuento (% o CRC si es monto fijo)", type: "number" },
        { name: "isActive", label: "Activa", type: "select", options: ["true", "false"] },
        { name: "productId", label: "ID producto", form: false },
        { name: "productName", label: "Producto", form: false },
        { name: "variationName", label: "Variación", form: false },
      ]}
      load={portalApi.offers}
      create={(input) => portalApi.createOffer({
        title: input.title,
        variationId: input.variationId,
        section: input.section,
        discountType: input.discountType,
        discountValue: Number(input.discountValue),
        isActive: input.isActive === "true",
      })}
      update={(id, input) => portalApi.updateOffer(id, {
        title: input.title,
        variationId: input.variationId,
        section: input.section,
        discountType: input.discountType,
        discountValue: Number(input.discountValue),
        isActive: input.isActive === "true",
      })}
      remove={portalApi.deleteOffer}
    />
  );
}
