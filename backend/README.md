# Backend local de Enatega

Este backend Django ofrece GraphQL para los storefronts multivendedor y
monovendedor, además de una API para el portal independiente de negocios. El
portal registra negocios, administra productos y ofertas, recibe pedidos
multivendedor y monovendedor, permite actualizar estados, gestiona repartidores
y asigna pedidos al repartidor elegible con menor ETA/distancia dentro de la
zona. Los pedidos multivendedor y monovendedor se guardan en la base de datos.

El checkout local acepta pago contra entrega. Pagos en línea, cupones,
complementos de productos, horarios programados y la gestión completa de tickets
todavía requieren integración. El inicio de sesión con Google funciona para
cuentas de negocio ya registradas; aún no crea negocios nuevos.

El despacho del administrador consulta los pedidos multivendedor existentes,
pero sus acciones de asignación de repartidor y cambio de estado todavía no
están conectadas al backend local. El panel permite crear y editar zonas;
eliminar zonas todavía requiere integración. La gestión de
pedidos y asignación existente del portal de negocios es independiente.
El panel puede consultar repartidores vinculados a negocios multivendedor; la
gestión de personal del administrador todavía no está implementada.

## Requisitos

- Python 3.12
- PostgreSQL 16 o Docker Desktop con Docker Compose
- Dependencias Django, Channels y Daphne (se instalan desde `requirements.txt`)

Para la primera instalacion en Windows, selecciona la opcion 7 del lanzador
`Iniciar-Enatega.bat` o ejecuta `start.bat`. El iniciador crea el entorno
virtual, instala las dependencias y crea `backend/.env`. Si se usa la base de
datos local predeterminada y Docker Desktop no esta instalado, ofrece instalarlo
con `winget` (puede solicitar permisos de administrador). Luego abre Docker
Desktop, crea e inicia el contenedor PostgreSQL con Docker Compose y espera a
que la base de datos este lista antes de aplicar las migraciones. Docker Desktop
debe estar usando el motor Linux. Si no tienes `winget`, instala Docker Desktop
manualmente y vuelve a iniciar el backend.

Para configurar todo manualmente desde esta carpeta, en PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Inicia Docker Desktop y espera a que indique que esta funcionando. Luego:

```powershell
$env:POSTGRES_PORT = "5432"
$env:DATABASE_URL = "postgresql://enatega:enatega-local@127.0.0.1:5432/enatega_dev"
docker compose up -d db
python manage.py migrate
python manage.py seed_demo_users
python manage.py seed_single_vendor_demo
python manage.py seed_multivendor_demo
python manage.py runserver 0.0.0.0:8000
```

Si el puerto `5432` esta ocupado, el arranque automatico busca un puerto libre
entre `5432` y `5499`. En los pasos manuales, cambia ambos valores anteriores
por el mismo puerto disponible.

La API local queda en `http://127.0.0.1:8000/graphql`. GraphiQL está habilitado
solo con `DJANGO_DEBUG=true`. Para apagar PostgreSQL, ejecuta
`docker compose down`; sus datos se conservan en el volumen local.

Los comandos de datos demo se niegan a ejecutarse con `DJANGO_DEBUG=false`.
Los hashes se guardan en la base de datos; las contraseñas no se almacenan en
texto plano.

Para probar el login local de la web multivendedor, usa
`demo-customer@enatega.com` con la contraseña `123123`. Es una cuenta de
demostración creada solo en modo DEBUG; no la uses en producción.
El modo del registro demo no limita a qué storefront puede entrar un cliente
autenticado; la web determina si muestra el catálogo single-vendor o
multivendedor.

El registro web por email y contraseña guarda la contraseña con hash y crea la
sesión del cliente. La configuración local omite la verificación de email y
teléfono para facilitar las pruebas; el envío y la validación real de códigos
OTP por correo/SMS aún requieren integrar un proveedor antes de producción.

Para habilitar el inicio de sesión con Google, crea un OAuth Client ID de tipo
Web en Google Cloud Console y autoriza los orígenes que usarás. Además de los
orígenes existentes, agrega `http://localhost:3004` para el portal local (o el
origen público que hayas configurado). Define el mismo ID en
`GOOGLE_CLIENT_ID` en `backend/.env` y en
`NEXT_PUBLIC_GOOGLE_CLIENT_ID` en `enatega-business-portal/.env.local`.
Django verifica la firma, audiencia, vigencia y correo verificado del ID token.
La cuenta debe coincidir con una cuenta de negocio existente. Reinicia el
backend y el portal tras cambiar la configuración. Sin un Client ID válido, el
portal muestra un error claro al usar Google.

## Conectar las apps

### Mapa de tarifas de taxi

En Administrador > Taxi > Tarifas, el mapa permite guardar el centro fijo del
radio base y dibujar tramos. Cambia el tamaño del radio en Configuración general.
Cuando hay centro, la tarifa base se aplica si recogida y destino están dentro
del círculo; sin centro se conserva la regla anterior de distancia entre puntos.
El radio de búsqueda de taxistas y la distancia máxima de viaje son independientes.

Para un tramo, dibuja primero la carretera del inicio al final y después una
zona cerrada que la rodee. Configura la tarifa por pasajero en cada sentido.
Las líneas se dibujan manualmente y no se ajustan automáticamente a calles:
el sistema usa la zona y la posición más cercana sobre la línea para decidir
el sentido, no calcula la ruta real por carretera. Revisa los dibujos antes de
activarlos. Si coinciden varios tramos, no se puede determinar el sentido o
falta la tarifa de ese sentido, se bloquea la solicitud y se pide confirmar
la tarifa con el negocio. Las tarifas entre lugares existentes se usan si
ningún tramo coincide; los viajes fuera del radio sin tarifa configurada usan
la tarifa larga estimada.

### Tipos de taxi y preferencias

La migracion `taxi.0002` agrega los tipos iniciales «Carro normal» y «Carro
amplio». Un administrador puede editarlos o desactivarlos en Taxi > Tipos de
carro. Los conductores ya creados deben elegir su tipo en la pestaña Taxi de la
app, indicar accesibilidad y activar las modalidades que ofrecen. Hasta que
seleccionen un tipo no apareceran en busquedas que exijan uno; los viajes
privados estan desactivados para conductores existentes hasta que los activen.

El cliente puede pedir un tipo, accesibilidad para silla de ruedas y viaje
compartido o privado. Si no hay conductores se ofrecen opciones disponibles
con la misma exigencia de accesibilidad; el cliente debe elegir y confirmar
otra solicitud. Un viaje privado reserva los asientos libres del vehiculo y
se cobra con la misma tarifa por pasajero. La disponibilidad puede cambiar
entre consultar las opciones y solicitar el viaje.
En la pantalla de destino, el mapa y el contador filtran por pasajeros, tipo
de carro, accesibilidad y modalidad seleccionados. El numero en cada taxi
indica asientos libres; verlo no garantiza que acepte la solicitud.

Las preferencias de accesibilidad son declaradas por el conductor y no
sustituyen una verificacion administrativa. Los viajes de pasajeros en moto
aun no estan implementados.

### Registro de prueba para conductores y repartidores

El registro esta deshabilitado por defecto. Exclusivamente para pruebas
locales con **datos e imagenes ficticios**, configura
`DRIVER_REGISTRATION_TEST_MODE=true` junto con `DJANGO_DEBUG=true` en el
entorno del backend y reinicialo. Nunca subas documentos reales: aun no existe
aviso de privacidad aprobado ni almacenamiento de produccion apropiado.
Aplica las migraciones pendientes solo despues de respaldar la base.
Para probar desde esta computadora, inicia el backend y usa la opcion 9 o L
del lanzador para abrir la app de repartidor en el navegador. Estas opciones
conectan la app al backend local. Si ya tenias la app web abierta con otra
configuracion de API, deten su servidor Expo y vuelve a iniciarla.

Desde la app multivendedor se puede solicitar taxi o reparto; una cuenta
existente de repartidor puede solicitar el otro servicio. Las solicitudes se
revisan en Administrador > Taxi > Solicitudes. Una cuenta nueva no puede
iniciar sesion hasta ser aprobada; las cuentas existentes conservan sus
permisos previos. Los repartidores de plataforma aprobados pueden recibir
pedidos multivendedor, sin modificar la asignacion monovendedor. La aprobacion
es una prueba del flujo, no una acreditacion de requisitos legales.

Un conductor puede registrar un carro para taxi y una moto para reparto. Si
su perfil de reparto pertenece a un negocio, el vehiculo de reparto solicitado
debe coincidir con el perfil existente. Todavia no se coordinan los despachos
de taxi y reparto para impedir asignaciones simultaneas: no operar ambos
servicios a la vez hasta implementar y verificar esa coordinacion.

Las tres imagenes JPG/PNG de prueba (maximo 256 KB cada una) se guardan en la
base de datos, no en archivos publicos, y solo un administrador autenticado
puede consultarlas. El plazo configurado es de diez años desde la solicitud;
el comando `python manage.py purge_driver_application_documents` elimina
copias vencidas. Debe programarse externamente para ejecutarse periodicamente:
no hay un planificador automatico en esta aplicacion. La retencion, copias de
seguridad y politica de privacidad deben revisarse antes de usar datos reales.

Los seis módulos tienen un `.env.local` ignorado por Git que apunta a
`http://127.0.0.1:8000`. Ya puedes abrirlos con el lanzador de la raíz después
de iniciar el backend. Si pruebas Expo en un teléfono, reemplaza `127.0.0.1`
por la IP LAN de tu PC en su `.env.local` y agrega esa IP a
`DJANGO_ALLOWED_HOSTS` en `backend/.env`; el teléfono no puede acceder al
`localhost` del PC. La API local entrega el token público que los clientes
solicitan antes de autenticar. El inicio de ambos modos ya responde con datos
demo. En single-vendor, el carrito y los pedidos COD se guardan en la base de
datos. No hay horarios programados configurados, por lo que `getScheduleByDay`
devuelve una lista vacía y el checkout ofrece únicamente "lo antes posible".
Búsqueda, favoritos, cupones, pagos en línea y tickets completos siguen
pendientes.

## Mapas y direcciones

`MAPS_MODE=public` (valor predeterminado) activa búsqueda y geocodificación
inversa con Nominatim y rutas con nombres de vías desde servicios públicos de
OpenStreetMap. Requiere conexión a Internet; los servicios públicos pueden
tener límites, cobertura incompleta y disponibilidad variable, por lo que no
son una garantía de operación para producción. El modo `mock` sirve para
pruebas locales, pero no ofrece calles reales ni una dirección por coordenadas.

Pide al cliente una dirección escrita con señas locales y que confirme el pin.
En comunidades rurales la ruta puede terminar en una vía cercana, no en la
entrada exacta. Los pedidos antiguos cuya dirección se guardó como texto
`latitud, longitud` no se corrigen automáticamente; confirma la dirección con
el cliente antes de despachar. Para uso comercial sostenido, configura un
proveedor de mapas con cobertura y capacidad adecuadas.

## Portal independiente para negocios

Desde la raíz, ejecuta `Iniciar-Enatega.bat` y elige `K` para iniciar el portal
localmente en `http://localhost:3004` o publicarlo temporalmente con Cloudflare.
También se puede iniciar manualmente:

```powershell
cd enatega-business-portal
npm ci
Copy-Item .env.example .env.local
npm run dev
```

`NEXT_PUBLIC_API_URL` debe apuntar a la URL base de Django, sin `/graphql`; por
ejemplo, `http://127.0.0.1:8000`. El lanzador crea `.env.local` si no existe y,
en modo Internet, entrega la URL HTTPS temporal del backend automáticamente.
Para despliegues con dominios propios, añade el origen exacto del portal a
`DJANGO_CORS_ALLOWED_ORIGINS` en `backend/.env` y reinicia Django.

Se puede crear un negocio desde el formulario de registro con email y
contraseña. Para la prueba local, el comando de datos demo prepara las cuentas:

- Monovendedor: `store@fastfresh.local` / `Store@12345`
- Multivendedor: `FalafelTmeer@yopmail.com` / `Yalla0014yalla0014@`

Google es opcional; requiere configurar un Client ID propio. Las contraseñas
del portal se guardan con hash. Antes de exponer el registro a producción,
habilita verificación/validación del negocio y configura un proveedor de pagos
si no deseas aceptar únicamente efectivo.

## Editor visual multivendedor

El administrador puede abrir `/visual-editor` en el panel multivendedor con su
sesión habitual. Permite editar banners, tipos y categorías, y asignar varios
tipos y categorías a cada negocio. Los cambios se guardan al pulsar Guardar;
la vista previa es ilustrativa. El panel anterior sigue disponible.

En `/visual-editor/appearance` se puede editar el nombre y el logotipo de la
plataforma, y opcionalmente reemplazar el pie compartido con secciones y
enlaces. Esta configuración solo se aplica al modo multivendedor. Para usarla
es necesaria la migración `0015_multivendorappearance`; no reorganiza ni
permite editar todavía todas las secciones de las demás páginas.

Instala las dependencias actualizadas y aplica las migraciones antes de usarlo.
La migración separa los banners existentes: conserva una copia para
singlevendedor y otra para multivendedor, sin establecer aislamiento completo
entre tiendas singlevendedor.

Las imágenes PNG, JPEG y WebP de hasta 5 MB se guardan en `backend/media` por
defecto (se puede cambiar con `DJANGO_MEDIA_ROOT`). En desarrollo Django sirve
`/media/`; con `DJANGO_DEBUG=false` hay que configurar el servidor web para
servir esa ruta desde el directorio persistente y respaldarlo junto con la base
de datos. La URL del backend configurada en el panel y la web debe ser
accesible desde los dispositivos clientes. Añade el origen del panel a
`DJANGO_CORS_ALLOWED_ORIGINS` si CORS no está abierto en desarrollo.

## Comprobaciones

```powershell
python manage.py check
python manage.py test
```

Las pruebas usan la base de datos de pruebas de Django. Para ejecutar la API,
sí se requiere PostgreSQL.
