# App móvil de tienda/vendedor

Las rutas de Expo Router están en [RUTAS_Y_MODULOS.md](../RUTAS_Y_MODULOS.md).
La app incluye login, pedidos, perfil, horario, ayuda, idioma, datos bancarios,
ganancias y billetera. El grupo `(protected)` protege la navegación del cliente,
pero no sustituye los permisos del servidor.

## Flujo de pedidos

```mermaid
sequenceDiagram
    actor Tienda
    participant App as App tienda
    participant API as Django GraphQL
    participant DB as PostgreSQL
    Tienda->>App: Inicia sesión
    App->>API: restaurantLogin [ACTUAL]
    API->>DB: Validar cuenta demo activa
    DB-->>API: Cuenta y tienda
    API-->>App: Token
    App->>API: Solicitar pedidos de su tienda [PENDIENTE]
    API->>DB: Filtrar pedidos por tienda y permiso [PENDIENTE]
    DB-->>API: Pedidos visibles [PENDIENTE]
    API-->>App: Lista de pedidos [PENDIENTE]
    Tienda->>App: Acepta/prepara/rechaza pedido
    App->>API: Cambiar estado [PENDIENTE]
    API->>DB: Validar transición y guardar evento [PENDIENTE]
    API-->>App: Estado confirmado [PENDIENTE]
```

```mermaid
flowchart TD
    A((Inicio)) --> B[Login de tienda]
    B --> C[Validar sesión en servidor]
    C --> D{Cuenta activa y rol tienda?}
    D -- No --> E[Denegar acceso]
    D -- Sí --> F[Filtrar pedidos por tiendas autorizadas]
    F --> G[Mostrar nuevos, en proceso y entregados]
    G --> H[Editar estado o disponibilidad]
    H --> I{El servidor autoriza y valida?}
    I -- No --> J[Mostrar error sin alterar el estado]
    I -- Sí --> K[Persistir operación y notificar interesados]
    E --> Z((Fin))
    J --> Z
    K --> Z
```

## Módulos de tienda

Productos, categorías, horarios, perfil, pedidos, ganancias, retiros y datos
bancarios requieren API y aislamiento por tienda. El backend local solo tiene
lecturas parciales de catálogo y login demo; no debe confiar en que ocultar una
ruta en la app proteja esos datos.
