# App móvil de repartidor

Las rutas de Expo Router están en [RUTAS_Y_MODULOS.md](../RUTAS_Y_MODULOS.md).
La app tiene inicio de sesión, ubicación, pedidos, chat, perfil, horario,
vehículo, ganancias y billetera. El backend local autentica cuentas demo de
repartidor, pero no ofrece pedidos, asignación, ubicación en vivo ni liquidación.
El mapa compartido puede mostrar la dirección escrita del cliente y los nombres
de vías que entregue el proveedor; esto no significa que la app rider tenga ya
un pedido asignado o tracking conectado al backend.

## Flujo operativo

```mermaid
sequenceDiagram
    actor Rider as Repartidor
    participant App as App rider
    participant API as Django GraphQL
    participant DB as PostgreSQL
    Rider->>App: Inicia sesión
    App->>API: riderLogin [ACTUAL]
    API->>DB: Validar cuenta demo activa
    DB-->>API: Cuenta
    API-->>App: Token
    App->>API: Solicitar pedidos disponibles [PENDIENTE]
    API-->>App: Asignaciones pendientes [PENDIENTE]
    Rider->>App: Abre el mapa de una entrega
    App-->>Rider: Muestra dirección escrita y vías disponibles [PARCIAL]
    Rider->>App: Acepta pedido y comparte ubicación
    App-->>API: Estado/ubicación autenticados [PENDIENTE]
    API-->>DB: Guardar asignación y eventos [PENDIENTE]
    API-->>App: Estado confirmado [PENDIENTE]
```

```mermaid
flowchart TD
    A((Inicio)) --> B[Login]
    B --> C{Token válido?}
    C -- No --> D[Mostrar error de acceso]
    C -- Sí --> E[Leer pedidos asignados]
    E --> F{Hay pedido elegible?}
    F -- No --> G[Esperar actualización]
    F -- Sí --> H[Ver ruta y detalle]
    H --> I[Aceptar/recoger/entregar]
    I --> J[Backend valida transición y alcance del rider]
    J --> K{Actualización aceptada?}
    K -- Sí --> L[Confirmar al cliente y tienda]
    K -- No --> M[Mostrar error y mantener estado]
    D --> Z((Fin))
    G --> Z
    L --> Z
    M --> Z
```

## Módulos de soporte

Ganancias, retiros, datos bancarios, horario, tipo de vehículo, idioma y ayuda
requieren consultas/mutaciones persistentes y autorización por repartidor. En
el backend local son pendientes aunque las pantallas móviles existan.
La asignación automática que funciona actualmente pertenece al portal de
negocios REST; no alimenta todavía la lista de pedidos de esta app rider.

## Selección simulada de candidatos

Existe una función de ranking cubierta por cuatro pruebas de backend. Solo
ordena candidatos ficticios con zona, tipo de vehículo, distancia y ETA
proporcionadas; no consulta repartidores reales, calcula rutas ni asigna pedidos.
Prefiere candidatos de hasta 5 km y amplía la búsqueda hasta 15 km; considera
bicicleta, moto y carro.

```mermaid
flowchart TD
    A[Pedido de prueba] --> B[Lista de candidatos ficticios]
    B --> C[Filtrar activos, disponibles, zona y vehículo]
    C --> D{Candidatos a 5 km?}
    D -- Sí --> E[Ordenar por ETA, distancia e ID]
    D -- No --> F{Hay candidatos hasta 15 km?}
    F -- Sí --> E
    F -- No --> G[Sin candidato]
    E --> H[Resultado de prueba, no asignación real]
```
