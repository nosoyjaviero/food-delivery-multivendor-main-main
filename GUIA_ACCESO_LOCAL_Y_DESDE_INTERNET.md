# Guia de acceso local y desde Internet para Enatega

Esta guia explica como probar las aplicaciones desde esta PC, como compartir una
prueba temporal con otra persona y que diferencia hay entre el enlace de una app
movil y el de una aplicacion web.

## Resumen rapido

- Al elegir una opcion que inicia una app o pagina, el lanzador pregunta
  **Local** o **Internet**.
- **Local** conserva el uso habitual de pruebas. No instala ni inicia Cloudflare
  y no cambia los archivos `.env`.
- **Internet** inicia solo el modulo elegido y el backend local. Si falta
  `cloudflared`, intenta instalarlo con WinGet y, si WinGet no esta disponible,
  descarga la version oficial y verifica su firma digital antes de usarla.
- Para una app movil se usa Expo Tunnel para distribuir el paquete de desarrollo
  y Cloudflare Tunnel para que la app alcance la API local.
- Para una app web se crean dos URLs temporales: una para la pagina y otra para
  la API.
- La opcion `J` sigue siendo un acceso directo para iniciar remotamente Rider.
  La opcion `7` tambien permite publicar solo la API.

La automatizacion inicia **una app remota a la vez**. No publica todos los
modulos juntos.

## Como llega una persona a la app

### App movil Android

La persona necesita:

1. Instalar el **development build** APK correspondiente a esa app. Expo Go no
   sustituye ese APK porque estas aplicaciones usan modulos nativos.
2. Abrir el QR/enlace de Expo que muestra la ventana de la app.
3. Tener Internet en el telefono.

Expo Tunnel entrega el codigo de desarrollo al telefono. Cloudflare Tunnel
publica temporalmente la API Django que sigue ejecutandose en esta PC. La opcion
de Internet configura las URLs de API, WebSocket y mapas para esa ejecucion.
Al iniciar, la consola muestra la URL de API y los valores `EXPO_PUBLIC_*` que
recibe la app. La URL de API termina en `/graphql`; el QR/enlace de Expo sirve
para cargar el codigo de la app y es una direccion diferente.

Para configurar Rider manualmente, copia
`enatega-multivendor-rider/.env.example` como `.env` en esa misma carpeta. Usa
la URL HTTPS del backend en `EXPO_PUBLIC_GRAPHQL_URL`, la misma URL con `wss://`
en `EXPO_PUBLIC_WS_GRAPHQL_URL`, y la URL base (sin `/graphql`) en
`EXPO_PUBLIC_MAPS_API_URL`. Si pruebas modo monovendedor, configura tambien
`EXPO_PUBLIC_SINGLE_VENDOR_GRAPHQL_URL` y
`EXPO_PUBLIC_SINGLE_VENDOR_WS_GRAPHQL_URL`. Reinicia Expo despues de editar el
archivo. En el modo Internet de `Iniciar-Enatega.bat` no hace falta editarlo:
el lanzador pasa estas variables automaticamente.

### App web en un navegador

La persona abre la URL publica que imprime el lanzador. Esa URL lleva al servidor
web local seleccionado. La pagina usa una segunda URL temporal para comunicarse
con la API Django.

El lanzador configura el origen web permitido por Django para esa sesion. No
compartas la URL de la API; comparte la URL de la pagina.

## Opciones del menu

Los puertos locales corresponden a los servidores que ejecuta el menu. En modo
Internet, el enlace publico es distinto y temporal.

| Opcion | Modulo | Acceso local | Acceso por Internet |
|---|---|---|---|
| `1` | Web de pedidos multivendedor | `http://localhost:3000` | URL web de Cloudflare + API |
| `2` | Panel multivendedor | `http://localhost:3001` | URL web de Cloudflare + API; exige escribir `PUBLICAR` |
| `3` | Panel monovendedor | `http://localhost:3002` | URL web de Cloudflare + API; exige escribir `PUBLICAR` |
| `4` | App de tienda Android | Expo, puerto `8082` | Expo Tunnel + API |
| `5` | App de cliente multivendedor Android | Expo, puerto `8081` | Expo Tunnel + API |
| `6` | App de repartidor Android | Expo, puerto `8087` | Expo Tunnel + API |
| `7` | Backend Django | `http://127.0.0.1:8000/graphql` | Solo API por Cloudflare |
| `8` | App de cliente multivendedor web | `http://localhost:8083` | URL web de Cloudflare + API |
| `9` | App de repartidor web | `http://localhost:8084` | URL web de Cloudflare + API |
| `A` | App de tienda web | `http://localhost:8085` | URL web de Cloudflare + API |
| `F` | App de cliente monovendedor Android | Expo, puerto `8088` | Expo Tunnel + API |
| `G` | App de cliente monovendedor web | `http://localhost:8086` | URL web de Cloudflare + API |
| `I` | Web de pedidos monovendedor | `http://localhost:3003` | URL web de Cloudflare + API |
| `J` | Acceso directo de Rider | Expo, puerto `8087` | Rider Android por Expo Tunnel + API |
| `K` | Portal de negocios | `http://localhost:3004` | URL web de Cloudflare + API |

El portal de negocios permite registrar un negocio monovendedor o
multivendedor, administrar su catálogo/ofertas, atender pedidos, administrar
sus repartidores y configurar la entrega. Para iniciarlo, selecciona `K` y
elige Local o Internet. Para arrancarlo manualmente, configura
`NEXT_PUBLIC_API_URL` en `enatega-business-portal/.env.local` con la URL base
del backend; en Internet usa la URL HTTPS temporal que imprime el lanzador.
Para una URL propia, configura también ese dominio en
`DJANGO_CORS_ALLOWED_ORIGINS` del backend.

Las opciones `B`, `C`, `D` y `H` siguen generando APKs locales; `E` sigue siendo
la limpieza segura. No crean tuneles ni preguntan el modo de acceso.

## Donde administrar negocios, productos y repartidores

1. Inicia el backend con `7` y espera a que indique que la API esta lista.
2. Abre el panel con `2` (**Panel multivendedor**) e inicia sesion como
   administrador.
3. En el panel, **General > Vendors/Stores** permite gestionar vendedores y
   negocios; **General > Riders** contiene el alta de repartidores.
4. Para el menu de un negocio, entra con su cuenta y usa
   **Store > Product Management > Foods** (y las secciones de categorias,
   opciones y complementos).

Importante: en este repositorio el panel tiene esas pantallas, pero el backend
Django local aun no implementa las mutaciones para crear o editar vendedores,
negocios, repartidores ni productos. Los formularios no podran guardar datos
reales contra esta API local. Al iniciar se cargan algunos datos demo; para
administracion completa se necesita conectar el backend completo de Enatega o
implementar esas operaciones. El detalle esta en
[`BACKEND_FALTANTES.md`](./BACKEND_FALTANTES.md).

## Iniciar una prueba remota

1. Ejecuta `Iniciar-Enatega.bat`.
2. Elige la app o pagina y responde `I` para **Internet**. Para abrir solo el
   backend, elige `7` y luego `I`. Para Rider Android puedes elegir `J`.
3. En una PC nueva, el lanzador instala `cloudflared` con WinGet si esta
   disponible. Si WinGet no existe o falla, descarga la version oficial
   compatible con Windows y verifica que su firma sea de Cloudflare antes de
   instalarla en el perfil de usuario. Si no puede verificarla, abre la pagina
   oficial y cancela el inicio remoto.
4. Espera a que Django y la app indiquen que estan listos. Para Android, instala
   el APK development build y escanea el QR de Expo. Para web, abre o comparte
   la URL de la app que imprime el lanzador.
5. Mantén abierta la ventana del lanzador y las ventanas de Django y la app.
   La PC debe permanecer encendida, conectada a Internet y sin suspenderse.
6. Al terminar, presiona Enter en la ventana del lanzador para cerrar los
   tuneles. Detén Django y la app con `Ctrl+C` en sus ventanas.

Si el puerto `8000` esta ocupado por el backend local de este repositorio, el
lanzador identifica ese proceso y pregunta si deseas detenerlo para iniciar
Django con el host y CORS del tunel. Escribe `DETENER` para confirmar; si el
proceso es de otra aplicacion, no lo cerrara y tendras que liberar el puerto
manualmente. Si el puerto de la app esta ocupado, cierra esa app antes de
reintentar.

## Que hace la configuracion remota

Para cada sesion remota, el lanzador:

- crea una URL aleatoria `trycloudflare.com` para Django;
- ejecuta Django con `DJANGO_DEBUG=false`, una clave temporal generada para esa
  ejecucion y `DJANGO_ALLOWED_HOSTS` limitado al host del tunel;
- para navegador, crea otra URL para el servidor web y limita CORS a ese origen;
- configura las variables `NEXT_PUBLIC_*` o `EXPO_PUBLIC_*` de la app hija;
- conserva las URLs de los tuneles solo en los procesos de esa sesion; no cambia
  `.env`, `.env.local` ni los valores que usa el modo local;
- no publica PostgreSQL ni inicia otras apps o paneles.

El tunel conecta a `127.0.0.1` de esta PC. No se necesita abrir puertos en el
router ni exponer el puerto `5432` de PostgreSQL.

## Mantener las pruebas locales

Selecciona `L` (**Local**) en el menu. Esa ruta conserva la configuracion local
existente y no instala Cloudflare.

- Para apps web en esta misma PC, usa las direcciones `localhost` de la tabla.
- Para una app movil en la misma red Wi-Fi, el telefono necesita poder alcanzar
  esta PC por LAN. En el telefono, `127.0.0.1` significa el propio telefono;
  usa la IP LAN de la PC cuando la configuracion local de la app lo requiera.
- No copies las URLs `trycloudflare.com` en los `.env` locales. Cambian al
  reiniciar el tunel y el lanzador ya las inyecta solo en modo Internet.
- Si una app local ya estaba abierta, ciérrala antes de iniciar la misma opcion
  en Internet, y viceversa.

## Seguridad y limites

Un Quick Tunnel es temporal, no es un despliegue de produccion y no agrega
autenticacion de Cloudflare. Cualquier persona que obtenga el enlace puede
intentar abrirlo. Comparte los enlaces solo con personas autorizadas y utiliza
datos de prueba.

Los paneles `2` y `3` son especialmente sensibles: el lanzador muestra una
advertencia y exige escribir `PUBLICAR` antes de abrirlos por Internet. La
confirmacion no reemplaza autenticacion ni protege credenciales. Si no necesitas
probarlos desde fuera, dejalos en modo local.

El enlace `trycloudflare.com` cambia al cerrar el tunel. Para un sitio estable
se necesita alojamiento permanente, un dominio y controles de acceso adecuados;
un Quick Tunnel no convierte este equipo en un servidor de produccion.

Por ultimo, un tunel solo resuelve la conectividad. El backend local aun no
implementa todas las operaciones de las apps ni las suscripciones GraphQL
necesarias para algunas funciones en tiempo real; esas funciones pueden seguir
sin operar aunque la app abra correctamente.
