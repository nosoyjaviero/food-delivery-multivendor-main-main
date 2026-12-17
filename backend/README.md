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

## Comprobaciones

```powershell
python manage.py check
python manage.py test
```

Las pruebas usan la base de datos de pruebas de Django. Para ejecutar la API,
sí se requiere PostgreSQL.
