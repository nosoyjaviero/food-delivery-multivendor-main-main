# Backend local de Enatega

Este backend Django ofrece GraphQL para autenticación de desarrollo, el inicio
multivendedor y el primer módulo del modo single-vendor: configuración pública,
restaurantes, cuisines, tipos de tienda, zonas de reparto, categorías, productos,
variaciones, ofertas, banners y consultas de detalle/productos similares. En
single-vendor también guarda el carrito de cada cliente, calcula el checkout y
registra pedidos en efectivo para consultar el historial. Los pagos en línea,
cupones, complementos de productos, horarios programados y la creación/gestión
de tickets todavía requieren integración.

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
Web en Google Cloud Console, autoriza los orígenes locales
`http://localhost:3000` y `http://127.0.0.1:3000`, y configura
`GOOGLE_CLIENT_ID` en `backend/.env`. El mismo ID público se entrega al cliente
web desde `webClientID`; Django verifica la firma, audiencia y vigencia del ID
token antes de iniciar sesión o crear una cuenta. Reinicia el backend tras
cambiar esta configuración. Sin un Client ID válido, la API informa que Google
login no está configurado.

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

## Comprobaciones

```powershell
python manage.py check
python manage.py test
```

Las pruebas usan la base de datos de pruebas de Django. Para ejecutar la API,
sí se requiere PostgreSQL.
