# App móvil de cliente

Incluye modo multivendedor y monovendedor. Las pantallas y nombres de
navegación están inventariados en [RUTAS_Y_MODULOS.md](../RUTAS_Y_MODULOS.md).
El menú inicia cada modo por separado y ofrece APKs con identificadores Android
distintos; el APK monovendedor requiere su propio archivo de configuración
Firebase.
El backend Django implementa autenticación demo, catálogo parcial, direcciones
y favoritos multivendedor; no implementa pedidos ni pagos.

## Descubrimiento, favoritos y compra

```mermaid
sequenceDiagram
    actor Cliente
    participant App as App cliente
    participant API as Django GraphQL
    participant DB as PostgreSQL
    Cliente->>App: Selecciona ubicación y explora
    App->>API: configuración y consultas de catálogo
    API->>DB: Leer tiendas, categorías y productos disponibles
    DB-->>API: Catálogo
    API-->>App: Resultados parciales [PARCIAL]
    Cliente->>App: Agrega/quita una tienda favorita
    App->>API: addFavourite(id) [ACTUAL]
    API->>DB: Actualizar favoritos de la cuenta autenticada
    DB-->>API: Favoritos persistidos
    API-->>App: Perfil y favoritos
    Cliente->>App: Continúa al carrito y checkout
    App-->>API: Carrito, pedido y pago [PENDIENTE]
```

```mermaid
flowchart TD
    A((Inicio)) --> B[Seleccionar ubicación]
    B --> C[Consultar y mostrar catálogo]
    C --> D{Inició sesión?}
    D -- No --> E[Solicitar acceso para guardar favorito]
    D -- Sí --> F[Alternar favorito en API]
    E --> G[Cliente inicia sesión]
    G --> F
    F --> H{API acepta y persiste?}
    H -- No --> I[Mostrar error; conservar estado anterior]
    H -- Sí --> J[Actualizar perfil y lista de favoritos]
    J --> K[Agregar productos al carrito]
    K --> L[Checkout/pedido/pago aún pendientes en backend local]
    I --> Z((Fin))
    L --> Z
```

## Interfaz web

La app móvil y el sitio de pedidos son clientes diferentes. Para mantener la
misma experiencia deben compartir tokens de diseño, tipografía, colores,
estados de carga/error, tema claro/oscuro y reglas de navegación responsiva; el
sitio actual necesita una adaptación visual explícita, no solo el mismo API.
Los paneles administrativos conservan sus flujos, pero pueden compartir la
identidad visual.
