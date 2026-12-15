# Servicios transversales pendientes del backend

Estos flujos son necesarios para varios módulos de las opciones 1, 2 y 3. Se
marcan como pendientes cuando el backend local aún no ofrece el servicio.

## 1. Autorización y protección de datos

Estado: los tokens firmados y la consulta de sesión demo funcionan. Faltan
permisos por acción, tienda y recurso; renovación/revocación; aislamiento
consistente entre clientes, vendedores y administradores.

### Secuencia

```mermaid
sequenceDiagram
    actor Usuario
    participant Cliente as Web/panel/app
    participant API as Django GraphQL
    participant Auth as Servicio de autorización
    participant DB as PostgreSQL
    Usuario->>Cliente: Solicita una acción
    Cliente->>API: Token, acción e ID de recurso
    API->>Auth: Validar token y permiso [PARCIAL]
    Auth->>DB: Leer rol, tienda y alcance [PENDIENTE]
    DB-->>Auth: Permisos [PENDIENTE]
    Auth-->>API: Permitir o denegar [PENDIENTE]
    API-->>Cliente: Resultado sin exponer datos ajenos
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Recibir token y acción]
    B --> C[Validar firma, expiración y cuenta]
    C --> D{Cuenta activa?}
    D -- No --> E[401 no autenticado]
    D -- Sí --> F[Resolver rol, tienda y recurso]
    F --> G{Tiene permiso explícito?}
    G -- No --> H[403 y registrar evento]
    G -- Sí --> I[Ejecutar operación]
    I --> J[Registrar acción sensible]
    E --> Z((Fin))
    H --> Z
    J --> Z
```

### Proceso

```mermaid
flowchart LR
    A[Solicitud autenticada] --> B[Middleware extrae principal]
    B --> C[Política valida rol y ámbito]
    C --> D{Autorizado?}
    D -- No --> E[Denegar y auditar]
    D -- Sí --> F[Ejecutar resolver]
    F --> G[Filtrar queryset por ámbito]
    G --> H[Responder datos mínimos]
```

## 2. Email, SMS, OTP y notificaciones push

Estado: los campos de tokens/configuración existen, pero no hay envío ni
verificación real de OTP, correo o push en el backend local.

### Secuencia

```mermaid
sequenceDiagram
    actor Usuario
    participant Web as Web/app
    participant API as Django GraphQL
    participant DB as PostgreSQL
    participant Proveedor as Email/SMS/FCM
    Usuario->>Web: Solicita código o aviso
    Web->>API: SendOtpToEmail / SendOtpToPhoneNumber [PENDIENTE]
    API->>DB: Crear código de un solo uso y vencimiento [PENDIENTE]
    API->>Proveedor: Enviar mensaje [PENDIENTE]
    Proveedor-->>API: Aceptado/fallido [PENDIENTE]
    Usuario->>Web: Introduce código
    Web->>API: VerifyOtp [PENDIENTE]
    API->>DB: Comparar hash, vencimiento e intentos [PENDIENTE]
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Usuario solicita envío]
    B --> C[Limitar frecuencia y validar destino]
    C --> D[Generar código aleatorio y guardar hash]
    D --> E[Enviar por proveedor]
    E --> F{Entrega aceptada?}
    F -- No --> G[Registrar fallo y permitir reintento limitado]
    F -- Sí --> H[Usuario entrega código]
    H --> I{Código vigente, correcto y no usado?}
    I -- No --> J[Incrementar intentos y rechazar]
    I -- Sí --> K[Marcar verificado y consumir código]
    G --> Z((Fin))
    J --> Z
    K --> Z
```

### Proceso

```mermaid
flowchart LR
    A[Web solicita notificación] --> B[Django valida identidad/destino]
    B -. integración pendiente .-> C[Cola de mensajes]
    C -. pendiente .-> D[Proveedor externo]
    D --> E[Resultado de entrega]
    E -. pendiente .-> F[(Notification/OTP y auditoría)]
    F --> G[Web consulta estado]
```

## 3. Carga y entrega de imágenes

Estado: catálogo guarda URLs de imagen. No existe el resolver `UploadImageToS3`,
almacenamiento configurado ni endpoint de carga en Django.

### Secuencia

```mermaid
sequenceDiagram
    actor Admin
    participant Panel
    participant API as Django GraphQL
    participant Storage as S3/almacenamiento
    participant DB as PostgreSQL
    Admin->>Panel: Selecciona imagen
    Panel->>API: UploadImageToS3 [PENDIENTE]
    API->>API: Validar tipo, tamaño, usuario y tienda [PENDIENTE]
    API->>Storage: Subir archivo con clave no predecible [PENDIENTE]
    Storage-->>API: URL/clave [PENDIENTE]
    API->>DB: Guardar referencia en producto/tienda [PENDIENTE]
    API-->>Panel: URL segura [PENDIENTE]
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Seleccionar archivo]
    B --> C[Validar extensión, MIME y tamaño]
    C --> D{Archivo válido y usuario autorizado?}
    D -- No --> E[Rechazar sin almacenar]
    D -- Sí --> F[Subir a almacenamiento privado/público controlado]
    F --> G[Guardar referencia y entidad]
    G --> H{Guardado de entidad tuvo éxito?}
    H -- Sí --> I[Devolver URL]
    H -- No --> J[Eliminar archivo huérfano]
    E --> Z((Fin))
    I --> Z
    J --> Z
```

### Proceso

```mermaid
flowchart LR
    A[Admin carga archivo] --> B[Panel solicita carga]
    B -. endpoint pendiente .-> C[Django valida]
    C -. pendiente .-> D[Storage]
    D -. pendiente .-> E[(Guardar referencia, no binario, en DB)]
    E --> F[Catálogo entrega URL al cliente]
```

## 4. Eventos en tiempo real

Estado: los clientes definen suscripciones de GraphQL para pedido, despacho,
rider, tracking y chat. Django local solo registra `GraphQLView` HTTP; no hay
consumidor WebSocket ni publicación de eventos.

### Secuencia

```mermaid
sequenceDiagram
    actor Cliente
    participant Web
    participant WS as Gateway WebSocket
    participant API as Django
    participant DB as PostgreSQL
    Cliente->>Web: Abre seguimiento
    Web->>WS: Subscribe OrderTracking [PENDIENTE]
    WS->>API: Validar token y autorización [PENDIENTE]
    API->>DB: Cargar estado inicial [PENDIENTE]
    API-->>WS: Estado actual [PENDIENTE]
    API-->>WS: Publicar evento al cambiar pedido [PENDIENTE]
    WS-->>Web: Estado/ubicación actualizados [PENDIENTE]
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Cliente abre canal]
    B --> C[Autenticar y autorizar suscripción]
    C --> D{Puede ver este pedido?}
    D -- No --> E[Cerrar canal]
    D -- Sí --> F[Enviar estado inicial]
    F --> G[Escuchar eventos de pedido/rider]
    G --> H{Hay evento nuevo?}
    H -- No --> G
    H -- Sí --> I[Filtrar por suscriptor y enviar actualización]
    I --> J{Canal sigue activo?}
    J -- Sí --> G
    J -- No --> Z((Fin))
    E --> Z
```

### Proceso

```mermaid
flowchart LR
    A[Pedido cambia] --> B[Servicio publica evento]
    B -. infraestructura pendiente .-> C[Canal de eventos]
    C -. pendiente .-> D[Gateway WebSocket]
    D --> E[Panel/cliente/rider autorizado]
    F[GraphQLView HTTP actual] -. no entrega suscripciones .-> D
```

## 5. Seguridad, auditoría y operación

Estado: la configuración protege la clave secreta cuando `DEBUG=false` y
restringe CORS en producción; hacen falta controles operativos y auditoría de
acciones de negocio antes de desplegar.

### Secuencia

```mermaid
sequenceDiagram
    actor Operador
    participant App as Web/API
    participant Seguridad as Validación y límites
    participant Log as Auditoría/monitorización
    participant DB as PostgreSQL
    Operador->>App: Ejecuta operación sensible
    App->>Seguridad: Validar token, permiso, límites e input
    Seguridad-->>Log: Registrar actor, acción y correlación [PENDIENTE]
    Seguridad->>DB: Operación en transacción
    DB-->>Seguridad: Éxito o error
    Seguridad-->>Log: Resultado y duración [PENDIENTE]
    Seguridad-->>App: Respuesta sin datos sensibles
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Recibir solicitud]
    B --> C[Validar host, origen, token e input]
    C --> D{Pasa controles?}
    D -- No --> E[Denegar, limitar y registrar evento]
    D -- Sí --> F[Ejecutar transacción]
    F --> G{Operación sensible?}
    G -- Sí --> H[Guardar audit log inmutable]
    G -- No --> I[Registrar métricas técnicas]
    H --> J[Responder sin secretos]
    I --> J
    E --> Z((Fin))
    J --> Z
```

### Proceso

```mermaid
flowchart LR
    A[Cliente/operador] --> B[API recibe solicitud]
    B --> C[Controles de seguridad]
    C --> D{Autorizada y válida?}
    D -- No --> E[Denegar y medir]
    D -- Sí --> F[Servicio de dominio]
    F --> G[(PostgreSQL con transacción)]
    F --> H[Logs, auditoría y métricas]
    G --> I[Respuesta controlada]
    H --> I
```

## 6. Mapas, geocodificación y rutas

Estado: se eligió MapLibre con OpenStreetMap para pruebas, pero la integración
no está implementada en las apps ni en el backend local. Geocodificación,
cálculo de rutas y ETA siguen pendientes. Las teselas públicas de OSM son solo
para pruebas y no deben tratarse como infraestructura comercial.

```mermaid
sequenceDiagram
    actor Usuario
    participant App as Web/app
    participant Mapa as MapLibre [PENDIENTE]
    participant Geo as Proveedor de geocodificación/rutas [PENDIENTE]
    participant API as Backend local
    Usuario->>App: Selecciona o confirma una dirección
    App->>Mapa: Mostrar mapa y marcadores [PENDIENTE]
    App->>Geo: Buscar dirección o calcular ruta [PENDIENTE]
    Geo-->>App: Coordenadas, ruta y ETA [PENDIENTE]
    App->>API: Guardar ubicación autorizada [PENDIENTE]
```
