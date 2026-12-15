# Opción 1: web de pedidos

## 1. Inicio y descubrimiento

Rutas: `/`, `/browse`, `/discovery`, `/deals`, `/store`, `/restaurants`.
Estado: lectura de catálogo **parcial**; ofertas y descubrimiento monovendedor
se consultan, pero los datos reales dependen de la carga del catálogo.
El menú inicia el mismo frontend en procesos separados: opción 1 en puerto 3000
con modo multivendedor y opción I en puerto 3003 con modo monovendedor.

### Secuencia

```mermaid
sequenceDiagram
    actor Cliente
    participant Web
    participant API as Django GraphQL
    participant DB as PostgreSQL
    Cliente->>Web: Abre inicio o descubrimiento
    Web->>API: singleVendorDiscovery / nearByRestaurantsPreview
    API->>DB: Lee configuración, banners, categorías y tiendas
    DB-->>API: Datos disponibles
    API-->>Web: Catálogo y configuración [PARCIAL]
    Web-->>Cliente: Renderiza secciones o estado vacío
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Web solicita configuración y catálogo]
    B --> C{Modo monovendedor?}
    C -- Sí --> D[Consultar singleVendorDiscovery]
    C -- No --> E[Consultar vistas previas de tiendas]
    D --> F{Hay datos activos?}
    E --> F
    F -- Sí --> G[Mostrar banners, categorías y tiendas]
    F -- No --> H[Mostrar estado vacío]
    G --> Z((Fin))
    H --> Z
```

### Proceso

```mermaid
flowchart LR
    subgraph Persona
        A[Explora inicio]
    end
    subgraph Aplicación
        B[Solicita datos por modo]
        C[Presenta secciones]
    end
    subgraph Backend_actual
        D[Resuelve lecturas de catálogo]
        E[(Lee PostgreSQL)]
    end
    A --> B --> D --> E
    E --> D --> C
```

## 2. Búsqueda y navegación del catálogo

Rutas: `/category/[slug]`, `/search/[slug]`, `/see-all/[slug]`,
`/shop-type/[slug]`, `/mapview/[slug]`.
Estado: `getCategoryItemsSingleVendor` permite búsqueda paginada dentro de una
categoría monovendedor; búsqueda global, subcategorías y filtros completos
están **pendientes**.

### Secuencia

```mermaid
sequenceDiagram
    actor Cliente
    participant Web
    participant API as Django GraphQL
    participant DB as PostgreSQL
    Cliente->>Web: Escribe búsqueda o elige categoría
    Web->>API: getCategoryItemsSingleVendor(categoryId, search, skip, limit)
    API->>DB: Filtra productos activos de esa categoría
    DB-->>API: Página y total
    API-->>Web: Resultados monovendedor [PARCIAL]
    Web-->>Cliente: Muestra productos
    Note over Web,API: Búsqueda global y filtros multivendedor [PENDIENTE]
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Cliente ingresa texto o selecciona categoría]
    B --> C{Hay categoryId?}
    C -- Sí --> D[Consultar productos paginados de esa categoría]
    C -- No --> E[Requiere búsqueda global pendiente]
    D --> F{La respuesta es válida?}
    F -- Sí --> G[Mostrar resultados y paginación]
    F -- No --> H[Mostrar error y permitir reintento]
    E --> I[Hoy no existe resolver global en Django]
    G --> Z((Fin))
    H --> Z
    I --> Z
```

### Proceso

```mermaid
flowchart LR
    A[Cliente define texto y filtros] --> B[Web construye consulta]
    B --> C{Consulta por categoría?}
    C -- Sí --> D[Django consulta PostgreSQL]
    D --> E[Web muestra resultados paginados]
    C -- No --> F[Implementar búsqueda global, filtros e índices]
    F -. pendiente .-> D
```

## 3. Tiendas, restaurantes y detalle de producto

Rutas: `/restaurant/[slug]/[id]`, `/store/[slug]/[id]`,
`/product/[foodId]`, `/restaurantInfo`.
Estado: el backend da vistas previas de restaurantes; detalle completo de tienda,
restaurante y producto está **pendiente**.

### Secuencia

```mermaid
sequenceDiagram
    actor Cliente
    participant Web
    participant API as Django GraphQL
    participant DB as PostgreSQL
    Cliente->>Web: Selecciona tienda o producto
    Web->>API: RestaurantByIdAndSlug / GetFoodDetails
    Note over API: Resolver de detalle [PENDIENTE]
    API-->>Web: Actualmente no hay respuesta de detalle compatible
    Web-->>Cliente: Mostrar error/estado vacío; no continuar al carrito
    Note over API,DB: Faltan disponibilidad, menú completo, horarios y datos de entrega
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Cliente abre una tarjeta]
    B --> C[Web solicita detalle por ID y slug]
    C --> D{Existe resolver de detalle?}
    D -- No, estado actual --> E[La pantalla no puede cargar el detalle]
    D -- Sí, objetivo --> F[Validar tienda activa y pertenencia del producto]
    F --> G[Leer producto, variaciones, complementos y horario]
    G --> H{Está disponible?}
    H -- Sí --> I[Mostrar detalle y opciones]
    H -- No --> J[Informar que no está disponible]
    I --> Z((Fin))
    J --> Z
    E --> Z
```

### Proceso

```mermaid
flowchart LR
    A[Web solicita detalle] --> B[API valida ID, slug y modo]
    B -. pendiente .-> C[(Leer entidad y relaciones)]
    C -. pendiente .-> D[Devolver detalle completo]
    D --> E[Web habilita opciones de compra]
    F[Hoy solo existen consultas de vista previa] -. parcial .-> B
```

## 4. Carrito y checkout

Rutas: `/order/checkout`.
Estado: carrito persistente, precios calculados por servidor, validación de zona
y checkout están **pendientes**.

### Secuencia

```mermaid
sequenceDiagram
    actor Cliente
    participant Web
    participant API as Django GraphQL
    participant DB as PostgreSQL
    Cliente->>Web: Agrega producto y opciones
    Web-->>API: GetUserCart / UserCartData [PENDIENTE]
    API-->>DB: Guardar líneas y cantidades [PENDIENTE]
    Cliente->>Web: Abre checkout
    Web-->>API: CalculateCheckout y validar dirección [PENDIENTE]
    API-->>DB: Verificar precio, stock, zona, cupón e impuestos [PENDIENTE]
    API-->>Web: Desglose autoritativo [PENDIENTE]
    Web-->>Cliente: Mostrar total para confirmar
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Agregar producto, variación y cantidad]
    B --> C[Backend valida que producto y precio sean vigentes]
    C --> D{Hay stock y pertenece a la tienda?}
    D -- No --> E[Rechazar línea y explicar motivo]
    D -- Sí --> F[Guardar/actualizar carrito]
    F --> G[Cliente selecciona dirección]
    G --> H[Validar dirección dentro de zona]
    H --> I[Calcular entrega, impuestos, cupón y propina en servidor]
    I --> J{Datos válidos?}
    J -- No --> K[Devolver errores por campo]
    J -- Sí --> L[Mostrar total calculado]
    L --> Z((Fin))
    E --> Z
    K --> Z
```

### Proceso

```mermaid
flowchart LR
    subgraph Cliente
        A[Selecciona productos y dirección]
        H[Confirma total]
    end
    subgraph Web
        B[Envía cambios del carrito]
        G[Muestra desglose]
    end
    subgraph Backend_pendiente
        C[Valida identidad y tienda]
        D[(Persistir carrito)]
        E[Valida inventario, zona y reglas]
        F[Calcula total sin confiar en el navegador]
    end
    A --> B --> C --> D --> E --> F --> G --> H
```

## 5. Cuenta de cliente, perfil y direcciones

Rutas: `/profile`, `/profile/settings`, `/profile/addresses`.
Estado: `profile` devuelve datos básicos; direcciones y preferencias persistentes
no están completas.

### Secuencia

```mermaid
sequenceDiagram
    actor Cliente
    participant Web
    participant API as Django GraphQL
    participant DB as PostgreSQL
    Cliente->>Web: Abre perfil con token
    Web->>API: profile
    API->>DB: Buscar DemoAccount [ACTUAL]
    DB-->>API: Nombre, email y teléfono
    API-->>Web: Perfil con addresses=[] y favourite=[] [PARCIAL]
    Cliente->>Web: Edita perfil o dirección
    Web-->>API: UpdateUser / CreateAddress [PENDIENTE]
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Enviar token de sesión]
    B --> C{Token válido y cuenta activa?}
    C -- No --> D[Solicitar inicio de sesión]
    C -- Sí --> E[Leer perfil actual]
    E --> F{Operación solo lectura?}
    F -- Sí --> G[Mostrar perfil]
    F -- No --> H[Validar y guardar cambios]
    H --> I[Hoy no hay mutación de perfil ni direcciones]
    D --> Z((Fin))
    G --> Z
    I --> Z
```

### Proceso

```mermaid
flowchart LR
    A[Cliente consulta o edita datos] --> B[Web manda token y cambios]
    B --> C[Django verifica cuenta]
    C --> D[(Leer cuenta)]
    D --> E[Responder perfil básico]
    B -. escritura pendiente .-> F[Crear modelos y CRUD de direcciones/preferencias]
    F -. pendiente .-> D
```

## 6. Autenticación y registro

Rutas: `/auth/login`, `/auth/forgot-password`, `/auth/reset`.
Estado: email/contraseña y registro demo están implementados. Google requiere
`GOOGLE_CLIENT_ID`; OTP, recuperación de contraseña, Apple y revocación de
sesión están **pendientes**.

### Secuencia

```mermaid
sequenceDiagram
    actor Cliente
    participant Web
    participant API as Django GraphQL
    participant DB as PostgreSQL
    participant Google
    Cliente->>Web: Ingresa email y contraseña
    Web->>API: login
    API->>DB: Verificar hash y estado [ACTUAL]
    DB-->>API: Cuenta cliente
    API-->>Web: Token firmado y perfil [ACTUAL]
    opt Google con Client ID configurado
        Web->>Google: Obtener ID token
        Google-->>Web: ID token
        Web->>API: login(type=google, idToken)
        API->>Google: Verificar firma, audiencia y vigencia [ACTUAL]
        API->>DB: Crear o actualizar DemoAccount
    end
    Note over Web,API: OTP, Apple, refresh y logout [PENDIENTE]
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Elegir email/contraseña o Google]
    B --> C{Email/contraseña?}
    C -- Sí --> D[Validar formato y contraseña]
    D --> E[Buscar cuenta activa y verificar hash]
    C -- No, Google --> F{Client ID configurado?}
    F -- No --> G[Devolver SOCIAL_LOGIN_NOT_CONFIGURED]
    F -- Sí --> H[Verificar ID token con Google]
    E --> I{Autenticación correcta?}
    H --> I
    I -- No --> J[Devolver error seguro]
    I -- Sí --> K[Emitir token y abrir sesión]
    K --> Z((Fin))
    G --> Z
    J --> Z
```

### Proceso

```mermaid
flowchart LR
    A[Cliente entrega credenciales] --> B[Web envía GraphQL]
    B --> C[Django valida entrada]
    C --> D[(DemoAccount y hash)]
    D --> E[Emitir token firmado]
    E --> F[Web guarda sesión]
    G[OTP y recuperación de contraseña] -. pendiente .-> C
    H[Revocar/renovar sesión] -. pendiente .-> C
```

## 7. Pagos

Rutas: `/stripe/success`, `/stripe/cancel`, `/stripe/pending`.
Estado: el backend local aún no crea pagos ni valida webhooks.

### Secuencia

```mermaid
sequenceDiagram
    actor Cliente
    participant Web
    participant API as Django GraphQL
    participant PSP as Stripe/PayPal
    participant DB as PostgreSQL
    Cliente->>Web: Confirma pedido y método de pago
    Web-->>API: Solicitar pago con ID de pedido [PENDIENTE]
    API-->>PSP: Crear intento con importe calculado [PENDIENTE]
    PSP-->>Web: Autorización/resultado
    PSP-->>API: Webhook firmado [PENDIENTE]
    API-->>DB: Guardar estado de pago y pedido [PENDIENTE]
    Web-->>Cliente: Mostrar resultado verificado
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Backend recibe pedido confirmado]
    B --> C[Recalcular importe y validar pedido]
    C --> D{Pedido válido?}
    D -- No --> E[Rechazar antes de cobrar]
    D -- Sí --> F[Crear intento en proveedor]
    F --> G{Proveedor autoriza?}
    G -- No --> H[Guardar fallo o pendiente]
    G -- Sí --> I[Esperar webhook firmado]
    I --> J{Firma e importe coinciden?}
    J -- No --> K[No marcar como pagado y alertar]
    J -- Sí --> L[Registrar pago y avanzar pedido]
    L --> Z((Fin))
    E --> Z
    H --> Z
    K --> Z
```

### Proceso

```mermaid
flowchart LR
    A[Cliente elige método] --> B[Backend calcula total]
    B -. pendiente .-> C[Proveedor autoriza o rechaza]
    C -. webhook firmado pendiente .-> D[Backend verifica evento]
    D -. pendiente .-> E[(Registrar Payment y transición del pedido)]
    E --> F[Web muestra resultado confirmado]
```

## 8. Historial, pedidos y seguimiento

Rutas: `/profile/order-history`, `/order/[id]/tracking`.
Estado: no existen modelos ni consultas de pedidos en Django.

### Secuencia

```mermaid
sequenceDiagram
    actor Cliente
    participant Web
    participant API as Django GraphQL
    participant DB as PostgreSQL
    participant Repartidor
    Cliente->>Web: Abre historial o seguimiento
    Web-->>API: Orders / SingleVendorOrderTracking [PENDIENTE]
    API-->>DB: Leer pedidos y eventos [PENDIENTE]
    DB-->>API: Pedido y estado [PENDIENTE]
    API-->>Web: Datos autorizados por cliente [PENDIENTE]
    Repartidor-->>API: Ubicación/estado [PENDIENTE]
    API-->>Web: Suscripción de seguimiento [PENDIENTE]
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Cliente solicita historial o pedido]
    B --> C[Validar token y propiedad del pedido]
    C --> D{Pertenece al cliente?}
    D -- No --> E[Responder no autorizado/no encontrado]
    D -- Sí --> F[Leer estado, líneas y pago]
    F --> G{Está en curso?}
    G -- Sí --> H[Actualizar ubicación/estado en vivo]
    G -- No --> I[Mostrar estado final e historial]
    H --> Z((Fin))
    I --> Z
    E --> Z
```

### Proceso

```mermaid
flowchart LR
    A[Cliente consulta pedido] --> B[Web solicita por token e ID]
    B -. pendiente .-> C[Django autoriza propietario]
    C -. pendiente .-> D[(Order, OrderItem y OrderEvent)]
    D --> E[Web presenta historial]
    F[Repartidor reporta eventos] -. pendiente .-> D
    D -. evento en vivo pendiente .-> E
```

## 9. Ayuda, reseñas y chat

Rutas: `/profile/customerTicket`, `/profile/getHelp`.
Estado: tickets, mensajes, chat y reseñas no tienen persistencia ni API local.

### Secuencia

```mermaid
sequenceDiagram
    actor Cliente
    participant Web
    participant API as Django GraphQL
    participant DB as PostgreSQL
    participant Soporte
    Cliente->>Web: Crea ticket, mensaje o reseña
    Web-->>API: CreateSupportTicket / ReviewOrder [PENDIENTE]
    API-->>DB: Guardar ticket o reseña [PENDIENTE]
    Soporte->>API: Responder o cambiar estado [PENDIENTE]
    API-->>DB: Guardar mensaje y estado [PENDIENTE]
    API-->>Web: Suscripción o consulta de mensajes [PENDIENTE]
    Web-->>Cliente: Mostrar conversación y resolución
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Cliente elige ayuda o califica pedido]
    B --> C[Validar sesión y relación con pedido]
    C --> D{Solicitud válida?}
    D -- No --> E[Mostrar error]
    D -- Sí --> F[Guardar ticket/reseña]
    F --> G[Asignar cola de soporte]
    G --> H[Agente responde y actualiza estado]
    H --> I[Notificar al cliente]
    I --> Z((Fin))
    E --> Z
```

### Proceso

```mermaid
flowchart LR
    A[Cliente envía solicitud] --> B[Web manda GraphQL]
    B -. pendiente .-> C[Django valida permisos]
    C -. pendiente .-> D[(Ticket, Message o Review)]
    D -. pendiente .-> E[Agente atiende]
    E -. pendiente .-> F[Notificar y cerrar]
    F --> G[Cliente ve respuesta]
```

## 10. Vouchers, favoritos, wallet y membresía

Rutas: `/profile/favorites`, `/profile/vouchers`, `/profile/wallet`,
`/profile/membership`, `/profile/referral`.
Estado: no hay persistencia ni operaciones locales para estos módulos.

### Secuencia

```mermaid
sequenceDiagram
    actor Cliente
    participant Web
    participant API as Django GraphQL
    participant DB as PostgreSQL
    Cliente->>Web: Guarda favorito, canjea cupón o consulta saldo
    Web-->>API: ToggleFavorite / SingleVendorVouchers / GetAllUserCredits [PENDIENTE]
    API-->>DB: Validar reglas y registrar movimiento [PENDIENTE]
    DB-->>API: Saldo/beneficio actualizado [PENDIENTE]
    API-->>Web: Resultado persistido [PENDIENTE]
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Cliente solicita beneficio]
    B --> C[Validar identidad, vigencia y límites]
    C --> D{Beneficio válido?}
    D -- No --> E[Informar motivo y no modificar saldo]
    D -- Sí --> F[Registrar movimiento con referencia única]
    F --> G[Actualizar wallet/favorito/membresía]
    G --> H[Devolver estado y saldo]
    H --> Z((Fin))
    E --> Z
```

### Proceso

```mermaid
flowchart LR
    A[Cliente utiliza beneficio] --> B[Web solicita operación]
    B -. pendiente .-> C[Django valida reglas]
    C -. pendiente .-> D[(Wallet, Voucher, Favorite o Subscription)]
    D -. pendiente .-> E[Registrar auditoría]
    E --> F[Web muestra estado actualizado]
```

## 11. Contenido informativo

Rutas: `/privacy`, `/terms`, `/rider`, `/forbidden`, `/not-found`.
Estado: términos y privacidad pueden leerse de configuración pública; el resto
es contenido de presentación/ruteo. No son un flujo de pedido.

### Secuencia

```mermaid
sequenceDiagram
    actor Visitante
    participant Web
    participant API as Django GraphQL
    Visitante->>Web: Abre términos o privacidad
    Web->>API: configuration / publicConfiguration [ACTUAL]
    API-->>Web: termsAndConditions y privacyPolicy
    Web-->>Visitante: Renderiza contenido
```

### Actividad

```mermaid
flowchart TD
    A((Inicio)) --> B[Visitante abre página informativa]
    B --> C{Contenido en configuración?}
    C -- Sí --> D[Mostrar contenido]
    C -- No --> E[Mostrar contenido estático o aviso]
    D --> Z((Fin))
    E --> Z
```

### Proceso

```mermaid
flowchart LR
    A[Administrador define texto] -. edición desde panel pendiente .-> B[(StoreConfiguration)]
    B --> C[Web obtiene configuración pública]
    C --> D[Visitante lee términos y privacidad]
```
