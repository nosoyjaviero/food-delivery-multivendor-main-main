# MapLibre, geocodificación y rutas

Este diagrama describe el servicio de mapas de Django y su integración con las
apps, la web y los paneles mediante MapLibre. El modo predeterminado es `mock`;
`public` utiliza proveedores OSM sujetos a sus límites y disponibilidad.

## Secuencia de búsqueda y rutas

```mermaid
sequenceDiagram
    actor Usuario
    participant App as Web / app móvil
    participant Tiles as OpenFreeMap (teselas)
    participant API as Django /api/maps
    participant Cache as Caché Django
    participant Geo as Nominatim
    participant Route as OSRM público

    App->>Tiles: Carga el estilo MapLibre y teselas del área visible
    Note over App,Tiles: La carga de teselas va directa al proveedor
    App->>API: GET /config
    API-->>App: modo, URL del estilo y atribución
    Usuario->>App: Busca dirección o destino
    App->>API: GET /search?q=...
    alt MAPS_MODE=mock
        API-->>App: Lugares ficticios de Costa Rica
    else MAPS_MODE=public
        API->>Cache: Busca resultado cacheado
        alt resultado no cacheado
            API->>Geo: Nominatim (límite de una consulta por segundo)
            Geo-->>API: Resultados geográficos
            API->>Cache: Guarda respuesta temporalmente
        end
        API-->>App: Resultados normalizados
    end
    App->>API: GET /route?startLat=...&vehicleType=...
    alt MAPS_MODE=mock
        API-->>App: Ruta y ETA ficticias
    else MAPS_MODE=public
        API->>Cache: Busca ruta cacheada
        alt ruta no cacheada
            API->>Route: OSRM para bicicleta o vehículo
            Route-->>API: Ruta, distancia y duración
            API->>Cache: Guarda ruta temporalmente
        end
        API-->>App: Coordenadas GeoJSON, distancia y duración
    end
    App-->>Usuario: Dibuja la ruta sobre MapLibre
```

## Simulación de repartidores

```mermaid
flowchart TD
    A[Desarrollo con MAPS_MODE=mock] --> B[GET /api/maps/demo-dispatch]
    B --> C{DJANGO_DEBUG habilitado?}
    C -- No --> D[404: endpoint no disponible]
    C -- Sí --> E[Filtrar disponibilidad y zona]
    E --> F[Aceptar bicicleta, moto y carro]
    F --> G[Buscar primero dentro de 5 km]
    G --> H{Hay candidatos?}
    H -- No --> I[Ampliar búsqueda hasta 15 km]
    H -- Sí --> J[Ordenar por ETA y distancia]
    I --> J
    J --> K[Devolver candidatos ficticios]
    K --> L[No guarda pedido ni asignación]
```

## Estado y límites

- **Implementado y probado:** endpoints de configuración, búsqueda, rutas,
  validación de coordenadas/vehículo y ranking ficticio. Hay pruebas dirigidas
  para los tres vehículos.
- **Integrado:** mapas cliente y repartidor, direcciones y checkout web,
  seguimiento, búsqueda de lugares y edición de ubicación/zonas en los paneles.
  Los clientes deben apuntar `EXPO_PUBLIC_MAPS_API_URL` o
  `NEXT_PUBLIC_MAPS_API_URL` al backend.
- **Pendiente:** despacho persistente, asignación real y ubicación en tiempo
  real. La integración usa proveedores públicos de teselas y no incluye SLA.
- Las teselas se piden directamente a OpenFreeMap; `mock` simula búsqueda y
  rutas, no descarga teselas ficticias. Los servicios públicos no ofrecen SLA
  y no se consideran una infraestructura comercial garantizada.
