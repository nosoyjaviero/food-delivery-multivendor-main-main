"use client";

import CrudPage from "@/components/CrudPage";
import { portalApi } from "@/lib/api";

export default function ProductsPage() {
  return (
    <CrudPage
      title="Productos"
      fields={[
        { name: "title", label: "Título" },
        { name: "categoryName", label: "Categoría", createOnly: true },
        { name: "price", label: "Precio (CRC)", type: "number" },
        { name: "description", label: "Descripción" },
        { name: "image", label: "Imagen (URL)" },
        { name: "variationName", label: "Nombre de variación", createOnly: true, required: false },
        { name: "isActive", label: "Activo", type: "select", options: ["true", "false"], updateOnly: true },
        { name: "isOutOfStock", label: "Sin stock", type: "select", options: ["false", "true"], updateOnly: true },
        { name: "categoryId", label: "ID categoría", form: false },
        { name: "variations", label: "Variaciones", form: false },
      ]}
      load={portalApi.products}
      create={(input) => portalApi.createProduct({
        title: input.title,
        categoryName: input.categoryName,
        price: Number(input.price),
        description: input.description,
        image: input.image,
        variationName: input.variationName || undefined,
      })}
      update={(id, input) => portalApi.updateProduct(id, {
        title: input.title,
        description: input.description,
        image: input.image,
        isActive: input.isActive === "true",
        isOutOfStock: input.isOutOfStock === "true",
        price: Number(input.price),
      })}
      remove={portalApi.deleteProduct}
    />
  );
}
