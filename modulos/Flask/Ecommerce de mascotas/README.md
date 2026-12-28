# ECommerce de Mascotas — Backend API (Flask + PostgreSQL + Redis)

API REST backend para la gestión de usuarios, catálogo de productos, carritos de compra, facturación (`Invoice`) y devoluciones parciales/totales (`Return`), construida con **Flask**, **SQLAlchemy ORM**, **PostgreSQL**, **JWT / RBAC** y **caché en Redis**.

---

## Diagrama Entidad-Relación (DER)

```mermaid
erDiagram
    USERS {
        int id PK
        varchar name
        varchar email UK
        varchar password_hash
        varchar role
        boolean is_active
        datetime created_at
    }

    PRODUCTS {
        int id PK
        varchar sku UK
        varchar name
        text description
        varchar category
        numeric price
        int stock
        boolean is_active
        datetime created_at
        datetime updated_at
    }

    CARTS {
        int id PK
        int user_id FK
        varchar status
        datetime created_at
        datetime updated_at
    }

    CART_ITEMS {
        int id PK
        int cart_id FK
        int product_id FK
        int quantity
        numeric unit_price
    }

    INVOICES {
        int id PK
        varchar invoice_number UK
        int user_id FK
        int cart_id FK
        varchar billing_address
        varchar payment_method
        varchar payment_reference
        numeric subtotal
        numeric total
        varchar status
        datetime created_at
    }

    INVOICE_ITEMS {
        int id PK
        int invoice_id FK
        int product_id FK
        int quantity
        int returned_quantity
        numeric unit_price
        numeric line_total
    }

    RETURNS {
        int id PK
        int invoice_id FK
        int invoice_item_id FK
        int quantity
        numeric refund_amount
        varchar reason
        datetime created_at
    }

    USERS ||--o{ CARTS : "tiene"
    USERS ||--o{ INVOICES : "recibe"
    CARTS ||--o{ CART_ITEMS : "contiene"
    PRODUCTS ||--o{ CART_ITEMS : "referenciado_en"
    CARTS |o--o| INVOICES : "convierte_en"
    INVOICES ||--o{ INVOICE_ITEMS : "detalla"
    PRODUCTS ||--o{ INVOICE_ITEMS : "vendido_en"
    INVOICES ||--o{ RETURNS : "registra"
    INVOICE_ITEMS ||--o{ RETURNS : "devuelve"

Roles y control de acceso (RBAC)

Rol Alcance principal

client:  Registro/login, gestión de su propio carrito abierto (open), checkout,
        consulta de sus propias facturas y solicitudes de devolución según reglas de negocio.

admin:  Todo lo de client más CRUD de usuarios (evitando auto-eliminación), creación/edición desactivación de productos (incluyendo include_inactive), listado/filtrado de carritos y      facturas de cualquier usuario, actualización/eliminación de facturas y gestión de  devoluciones.        


Endpoints principales

Los endpoints protegidos requieren autenticación por token (@token_required) y, cuando aplique, validación de rol (@role_required("admin")).

Autenticación y usuarios
POST /api/auth/register — Registra un usuario forzando el rol client.

POST /api/auth/login — Autentica credenciales y emite token JWT.

GET /api/users — Lista usuarios (admin).

GET /api/users/<id> — Obtiene un usuario (admin).

POST /api/users — Crea un usuario (admin).

PATCH /api/users/<id> — Actualiza datos/rol/estado (admin).

DELETE /api/users/<id> — Elimina un usuario (admin, bloqueando auto-eliminación).

Productos
GET /api/products — Lista productos activos (o todos con ?include_inactive=true para admin); soporta filtro por ?category=.

GET /api/products/<id> — Obtiene el detalle de un producto.

POST /api/products — Crea un producto (admin).

PUT /api/products/<id> / PATCH /api/products/<id> — Edita un producto (admin).

DELETE /api/products/<id> — Desactiva un producto (is_active = False, admin).

Carritos, checkout, facturas y devoluciones
GET /api/carts/current — Consulta el carrito abierto del usuario (solo lectura; 404 si no existe).

POST /api/carts — Crea explícitamente un carrito abierto (409 si ya existe uno abierto).

GET /api/carts — Lista carritos (propios o filtrados por user_id si es admin).

POST /api/carts/<id>/cancel — Cancela un carrito abierto.

POST /api/carts/items — Agrega o acumula un producto en el carrito abierto validando stock.

PATCH /api/carts/items/<item_id> — Actualiza cantidad de un ítem.

DELETE /api/carts/items/<item_id> — Elimina un ítem del carrito.

POST /api/carts/checkout — Descuenta stock en lote, genera Invoice (paid) y marca el carrito como checked_out.

GET /api/invoices — Lista facturas.

GET /api/invoices/<invoice_number> — Consulta factura por número.

PATCH /api/invoices/<id> — Actualiza dirección de facturación o estado (paid, partially_returned, returned, cancelled).

DELETE /api/invoices/<id> — Elimina factura y restaura stock pendiente de devolver.

POST /api/invoices/<invoice_number>/returns — Registra devolución parcial o total, reintegra stock y actualiza el estado de la factura.


Caché con Redis y prevención de N+1


Claves y TTL: el servicio de productos cachea listados (products:list:inactive={0|1}:cat={categoria}) respetando CACHE_DEFAULT_TTL (por defecto 300 s) y soporta TTL dedicado para detalle.

Invalidación: al crear, actualizar o desactivar un producto —y también tras checkout_cart, delete_invoice y create_return cuando muta stock— se invoca invalidate_product_caches(product_id) para evitar lecturas obsoletas.

Eager loading y lotes: en sales_service.py, _cart_options() y _invoice_options() usan selectinload + joinedload para evitar N+1 al serializar, y tanto checkout_cart como delete_invoice precargan productos con Product.id.in_(product_ids).

Justificaciones técnicas
Snapshot de precios e ítems (CartItem.unit_price, InvoiceItem.unit_price / line_total): protege el historial contable frente a cambios futuros en Product.price.

Restricciones a nivel de BD (CheckConstraint y UniqueConstraint): impiden stock/precios negativos, devoluciones mayores a la cantidad comprada (returned_quantity <= quantity) y duplicados de producto por carrito/factura.

Separación en capa de servicios (product_service.py, sales_service.py): centraliza validaciones, transacciones (commit/rollback), invalidación de caché y reglas de autorización fuera de los blueprints.

Invalidación diferida en sales_service.py: evita importaciones circulares con product_service.py al invalidar caché luego de confirmar cambios de stock.



Configuración y ejecución


1. Variables de entorno
Copia .env.example a .env y completa tus credenciales locales (nunca subas .env):

PowerShell
Copy-Item .env.example .env

Variables clave: DATABASE_URL, JWT_SECRET_KEY, REDIS_URL, CACHE_DEFAULT_TTL, PORT, FLASK_DEBUG.

2. Levantar PostgreSQL y Redis
Asegúrate de tener ambos servicios activos en los puertos configurados (5432 y 6379) y la base de datos creada (por ejemplo pet_ecommerce_db).

3. Instalar dependencias y correr la API

PowerShell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe .\run.py

4. Correr los tests
PowerShell
.\venv\Scripts\python.exe .\run_tests.py

Esto ejecuta la suite con pytest y genera el reporte en test_report.txt (8 passed).