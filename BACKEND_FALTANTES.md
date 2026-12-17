# Auditoría de lo que falta en el backend

Actualizado el 17 de diciembre de 2026 contra el código de `backend/` y los
flujos web y del portal de `Iniciar-Enatega.bat`.

## Resumen

El backend Django actual es un MVP para autenticación, catálogo y pedidos COD.
Ahora incluye un portal independiente de negocios con API REST para catálogo,
ofertas, pedidos y repartidores, además de checkout multivendedor persistente.
**No es todavía el backend completo de Enatega**: pagos en línea, cupones,
complementos, suscripciones en vivo y gran parte de los formularios del panel
administrativo aún requieren integración.

Los flujos paso a paso por módulo, incluyendo los que aún no tienen API, están
en [diagramas/](./diagramas/README.md).
El recorrido desde el formulario del panel hasta categorías y productos está
en [RECORRIDO_NEGOCIO_PRODUCTOS.me](./RECORRIDO_NEGOCIO_PRODUCTOS.me).

La API local está en `/graphql` y `/graphql/`. Las funciones del portal están en
`/api/portal/`; mapas en `/api/maps/`. Aún no hay servidor GraphQL de
suscripciones, endpoint de archivos ni webhook de pagos.

El portal se inicia desde la opción `K` de `Iniciar-Enatega.bat`:
`http://localhost:3004` en local, o mediante el enlace temporal de Cloudflare.
Permite registrar negocios con email/contraseña y, si se configura OAuth,
iniciar sesión con Google en una cuenta existente.

### Avance de implementación: direcciones y favoritos de cliente

Se añadió el modelo persistente `CustomerAddress` y las mutaciones
`createAddress`, `editAddress`, `deleteAddress` y `selectAddress`. El perfil y
las respuestas de login ahora incluyen las direcciones guardadas. La API valida
coordenadas geográficas, UUID, longitudes de campos, sesión de cliente y
propiedad; al crear selecciona la primera dirección, mantiene una selección por
cliente y al borrar la seleccionada elige otra existente.

Validación del backend: `manage.py check`, `makemigrations --check --dry-run` y
las 26 pruebas Django pasaron con SQLite en memoria. PostgreSQL no se pudo
validar en este entorno: la conexión
local configurada en `127.0.0.1:5432` rechazó la contraseña. La migración nueva
debe aplicarse al iniciar el backend con `manage.py migrate`.

## Lo que sí está implementado

### Autenticación local

Se persisten cuentas de demostración en `DemoAccount`; las contraseñas se
guardan con hash. Hay login de cliente, tienda, repartidor y administrador
demo, registro de cliente con email/contraseña, consulta de existencia de email
y teléfono, y lectura de la sesión de cliente y administrador.

Google Login verifica un ID token si se configura `GOOGLE_CLIENT_ID`. El login
de clientes puede crear cuentas; el portal acepta Google solo para una cuenta
de negocio ya registrada. Sin ese Client ID no está habilitado. Los códigos de
email/SMS no se envían ni se verifican; Apple Login tampoco está implementado.
El refresh token se incluye en la respuesta de login, pero no existe una
mutación para renovarlo ni cerrar sesión. El campo `permissions` de la sesión
está vacío. Las consultas
administrativas `users`, `user` y `usersPaginated` ahora requieren token válido
con rol `ADMIN`; anónimos y clientes se rechazan. Las demás operaciones
administrativas aún requieren autorización explícita.

### Lectura de configuración y catálogo

Estas son **todas las consultas raíz** definidas actualmente por el esquema
Django:

`ownerSession`, `profile`, `userFavourite`, `singleVendorDiscovery`,
`getCategoryItemsSingleVendor`, `publicConfiguration`, `configuration`,
`banners`, `attachedCuisines`, `nearByRestaurantsCuisines`,
`nearByRestaurantsPreview`, `mostOrderedRestaurantsPreview`,
`topRatedVendorsPreview`, `recentOrderRestaurantsPreview`,
`fetchAllShopTypes` y `zones`.

Hay modelos y datos demo para configuración, restaurantes, categorías,
productos, variaciones, ofertas, banners, cocinas, tipos de tienda y zonas. El
portal ofrece REST CRUD de productos, una variación/precio principal y ofertas,
con aislamiento por negocio.
`profile` y el payload de login devuelven las direcciones persistidas del
cliente. El modelo local persiste favoritos de restaurantes y `addFavourite`
los alterna para la cuenta autenticada; `userFavourite` devuelve el catálogo
activo favorito. La consulta `recentOrderRestaurantsPreview` existe, pero
siempre devuelve una lista vacía.
El catálogo no tiene mutaciones GraphQL de administración; las operaciones
CRUD recién descritas están disponibles solo mediante la API REST del portal.

### Mutaciones actuales

Las mutaciones raíz actuales incluyen `ownerLogin`, `login`, `createUser`,
`restaurantLogin`, `riderLogin`, `emailExist`, `phoneExist`, `metricsGeneral`,
`createAddress`, `editAddress`, `deleteAddress`, `selectAddress`,
`userCartData`, `updateUserCartCount`, `clearCart`,
`toggleFavoriteFoodSingleVendor` y `placeOrder`. Esta última conserva el
checkout monovendedor y crea pedidos multivendedor COD cuando recibe un
restaurante e items.

El esquema no define ninguna suscripción. Por lo tanto, cualquier operación del
frontend que solicite otra consulta, mutación o suscripción raíz no está
implementada en esta API, aunque su pantalla y su documento GraphQL existan.

### Selección de repartidor y despacho

El ranking existente se reutiliza en el despacho persistente del portal. Filtra
repartidores activos, disponibles y de la zona correcta; acepta bicicleta,
moto o carro; ordena por ETA/distancia en el radio inicial de 5 km y luego
amplía hasta 15 km. El portal guarda la asignación y reserva al repartidor,
permite actualizar los estados válidos y libera al repartidor al finalizar o
cancelar. La ubicación se captura desde el portal; aún no existe actualización
en vivo ni ETA por ruta real.

### Mapas y rutas gratuitas (parcial)

El backend expone `GET /api/maps/config`, `GET /api/maps/search?q=...`,
`GET /api/maps/route?...` y `GET /api/maps/demo-dispatch`. `MAPS_MODE=mock`
usa lugares y rutas ficticias; `MAPS_MODE=public` usa Nominatim para geocodificar
y OSRM público para calcular rutas. El endpoint de despacho solo responde en
desarrollo con modo `mock`, no crea pedidos ni asigna repartidores. La API
valida coordenadas y vehículo y cachea las respuestas de proveedores públicos.

La app cliente, el repartidor, el seguimiento web, la selección de direcciones
y el checkout usan MapLibre; los mapas administrativos de ubicación y zonas
también se migraron. La búsqueda de lugares usa `/api/maps/search` y requiere
`NEXT_PUBLIC_MAPS_API_URL` (o `NEXT_PUBLIC_SERVER_URL`) en la web y el panel.
Los clientes móviles requieren `EXPO_PUBLIC_MAPS_API_URL`. Los servicios
públicos no tienen SLA ni deben asumirse aptos para producción; las teselas se
solicitan directamente al proveedor y la geocodificación pública debe respetar
sus límites. La simulación no persiste despacho.

## Trabajo pendiente

| Prioridad | Área | Qué falta en Django | Operaciones que ya pide el frontend |
| --- | --- | --- | --- |
| P0 | Detalle y búsqueda del catálogo | Consultar restaurante y producto por ID/slug; buscar productos en todos los modos; categorías/subcategorías generales; similares, relacionados y populares. | `RestaurantByIdAndSlug`, `GetFoodDetails`, `SearchSingleVendorFoods`, `GetSimilarFoods`, `RelatedItems`, `PopularItems`, `subCategories`. |
| P0 | Direcciones y perfil | **Direcciones persistentes y CRUD/select implementados. Favoritos de restaurantes implementados en el backend local.** Falta actualizar perfil y preferencias y completar el perfil monovendedor. | `UpdateUser`, `SingleVendorProfile`; favoritos de productos monovendedor. |
| P0 | Carrito y cálculo | Carrito persistente por usuario; agregar/quitar/actualizar artículos y opciones; validar stock; calcular subtotal, impuestos, entrega, propina, descuentos y mínimo de compra en servidor. | `GetUserCart`, `UserCartData`, `ClearCart`, `UpdateUserCartCount`, `CalculateCheckout`, `Coupon`. |
| P0 | Checkout y pedidos | **Checkout COD monovendedor y multivendedor, persistencia de pedidos/items, historial, detalle y seguimiento implementados.** Falta cancelación/autoservicio, notificaciones y pagos en línea. | `PlaceOrder`, `SingleVendorPlaceOrder`, `GetUsersActiveOrders`, `GetUsersPastOrders`, `SingleVendorOrderDetailsPage`, `SingleVendorOrderTracking`; no hay `AbortOrder`. |
| P0 | Pagos | Integración real con Tilopay, Stripe y PayPal; crear y confirmar pagos; verificar firmas de webhook; registrar reembolsos y estados sin confiar en el importe enviado por el cliente. | Checkout, `SingleVendorPaymentSuccess` y flujos de pago de la web. |
| P0 | Moneda CRC | Configurar CRC/USD seleccionable en servidor; obtener y cachear una tasa oficial; fijar la tasa, moneda e importe convertidos en cada cotización/pedido; y validar que el proveedor de pago contratado acepte CRC. Nada de esto habilita hoy cobros en CRC. | `SAVE_CURRENCY_CONFIGURATION`, checkout y pagos. |
| P1 | Administración de tiendas | El portal registra negocios y cada cuenta administra su perfil/tienda; faltan CRUD de personal, gestión central de todos los vendedores/tiendas y permisos completos del panel administrativo. | `CreateVendor`, `EditVendor`, `DeleteVendor`, `CreateRestaurant`, `EditRestaurant`, `CreateStaff`, `GetVendor`, `RestaurantByOwner`, `UsersPaginated`, `StaffsPaginated`. |
| P1 | Administración de catálogo | El portal implementa CRUD de productos, una variación/precio principal y ofertas de producto para el negocio autenticado. Faltan subcategorías, opciones, complementos, múltiples variaciones desde la interfaz y las mutaciones administrativas generales. | `CreateFood`, `EditFood`, `DeleteFood`, `CreateCategory`, `EditCategory`, `DeleteCategory`, `CreateOptions`, `CreateAddons`, `CreatePriceForProduct`, `UpdateFoodOutOfStock`. |
| P1 | Operación de pedidos y repartidores | El portal persiste perfiles de repartidores y asignaciones; aplica transiciones de estado y asignación automática por zona/ETA/distancia. Faltan ubicación en vivo, ETA por ruta, aceptación/rechazo y panel administrativo global. | `GetActiveOrders`, `allOrdersPaginated`, `ordersByRestId`, `UpdateStatus`, `AssignRider`, `OrderFilterOptions`, `RidersByZone`. |
| P1 | Mapas y geocodificación | API básica de configuración, búsqueda, rutas y simulación implementada e integrada con MapLibre en apps, web y paneles. La simulación no persiste despacho ni ubicación en tiempo real. Para producción se requiere proveedor de teselas/rutas con SLA y configuración CORS de los orígenes reales. | Mapas de ubicación, dirección, zonas, despacho y seguimiento en web y apps. |
| P1 | Actualizaciones en vivo | WebSockets y autenticación de suscripciones para pedidos, despacho, ubicación del repartidor y mensajes. El endpoint actual usa `GraphQLView` HTTP y no implementa ninguna suscripción. | `SubscriptionOrder`, `SubscriptionDispatcher`, `SubscriptionOrderTracking`, `RiderUpdated`, `SubscriptionRiderLocation`. |
| P1 | Cupones y promociones | El portal permite CRUD de ofertas/descuentos de producto. Faltan cupones y sus reglas de elegibilidad/uso, además del CRUD de banners. | `CreateCoupon`, `editCoupon`, `DeleteCoupon`, `createRestaurantCoupon`, `CreateFoodDeal`, `UpdateFoodDeal`, `CreateBanner`, `editBanner`, `DeleteBanner`. |
| P1 | Zonas y configuración | El portal configura la zona del negocio, tarifas, mínimo de compra, tiempo estimado y disponibilidad. Falta CRUD global de zonas, horarios y configuración avanzada del panel. | `CreateZone`, `EditZone`, `DeleteZone`, `UpdateTimings`, `updateDeliveryBoundsAndLocation`, `UpdateDeliveryOptions`, `SAVE_APP_CONFIGURATION`, `SAVE_CURRENCY_CONFIGURATION`. |
| P2 | Finanzas | Cálculo y liquidación de comisiones; libro contable; billeteras; historial y solicitudes de retiro con aprobación y trazabilidad. | `GetEarning`, `TransactionHistory`, `WithdrawRequests`, `CreateWithdrawRequest`, `UpdateWithdrawRequest`, `UpdateCommission`. |
| P2 | Opiniones y soporte | Guardar reseñas/calificaciones; tickets y mensajes persistentes; permisos por cliente/tienda/administrador; chat en tiempo real. | `GetReviewsByRestaurant`, `ReviewOrder`, `CreateSupportTicket`, `GetSingleSupportTicket`, `GetTicketMessages`, `CreateMessage`, `SendChatMessage`. |
| P2 | Funciones adicionales | Notificaciones push/email/SMS, referidos, créditos, membresías/suscripciones, propinas, auditoría y reportes/dashboards con datos reales. | `SendNotificationUser`, `GetMyReferralCode`, `GetAllUserCredits`, `GiveUserCredits`, `GetAllSubscriptionPlans`, `CreateSubscription`, `CreateTipping`, `AuditLogs`, consultas `GetDashboard*`. |
| P2 | Archivos e imágenes | Subida segura, almacenamiento y entrega de imágenes; límites, tipos permitidos y autorización. Los modelos actuales guardan URLs, pero no hay endpoint de subida. | `UploadImageToS3` y formularios de carga del panel. |

Las operaciones citadas son nombres encontrados en las consultas/mutaciones de
los clientes. Que el cliente tenga una operación no implica que Django la
exponga. Los ejemplos no reemplazan el inventario completo del frontend.

### Alcance de monedas y cobro CRC

El backend expone una moneda/símbolo de configuración para mostrar precios,
pero no contiene conversión oficial, selección de moneda por cliente, órdenes,
cotizaciones ni pagos reales. Antes de cobrar en CRC se debe elegir y configurar
un proveedor compatible con la cuenta del negocio. La API oficial de Hacienda
consultada es
[`api.hacienda.go.cr/indicadores/tc/dolar`](https://api.hacienda.go.cr/indicadores/tc/dolar);
devuelve compra, venta, fecha y valor. La usuaria indicó usar la tasa **compra**
para la conversión. La tasa debe consultarse en el servidor, almacenarse con
fecha/fuente y quedar congelada en el pedido; nunca se debe aceptar el total
convertido que envía el navegador. Hasta que exista el flujo de pedidos y el proveedor
verificado, la app no debe presentar CRC como pago completado ni confirmar un
cobro.

## Datos que hay que modelar para completar el flujo

Como mínimo, además de ampliar los modelos de catálogo existentes, hacen falta
entidades persistentes para carritos, pedidos y líneas de pedido, pagos,
cupones/usos, reseñas, asignaciones y ubicación de repartidor,
personal/permisos, tickets/mensajes y movimientos financieros. Las direcciones
de clientes ya tienen persistencia; referidos, créditos y suscripciones se
pueden añadir después del flujo principal.

Los importes, descuentos, comisiones, permisos y cambios de estado deben
validarse en el servidor. No se debe aceptar como fuente de verdad el precio,
el rol, el estado del pedido ni el total calculado por el navegador.

## Requisitos para producción

- Sustituir cuentas y permisos demo por autenticación y autorización completas
  por rol, tienda y recurso; completar renovación/revocación de sesión y
  recuperación de contraseña.
- Integrar proveedores reales de email, SMS/OTP, pagos, almacenamiento de
  imágenes y notificaciones. Google necesita credenciales configuradas;
  mantener Apple Login como pendiente hasta integrarlo.
- Implementar suscripciones con WebSockets si se mantienen los clientes
  actuales, o cambiar los clientes a un mecanismo HTTP compatible.
- Añadir límites de solicitudes, auditoría útil, registros/monitorización,
  secretos de producción, copias de seguridad y pruebas de autorización y
  concurrencia.
- Completar pruebas de integración para cada flujo antes de habilitarlo en las
  pantallas.

## Orden recomendado de implementación

1. Definir usuarios, roles/permisos, direcciones y catálogo editable.
2. Terminar el flujo cliente: detalle, carrito, cálculo, dirección y pedido.
3. Integrar pagos y las consultas de historial/seguimiento.
4. Habilitar paneles para gestionar catálogo, tiendas, pedidos y despacho.
5. Añadir tiempo real, finanzas, soporte, notificaciones y funciones de
   fidelización.
6. Endurecer configuración de producción y completar pruebas de integración.

## Alcance de esta auditoría

Esta lista describe diferencias entre el esquema Django actual y las
operaciones que aparecen en los clientes de las opciones 1, 2 y 3. No declara
que cada módulo del frontend esté completo ni que todas sus pantallas ya puedan
funcionar. Las apps móviles comparten parte de estas carencias, especialmente
pedidos, perfil, pagos y suscripciones en tiempo real.
