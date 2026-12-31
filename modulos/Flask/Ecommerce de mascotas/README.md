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
```

## Roles y control de acceso (RBAC)

- **`client`:** Registro/login, consulta de perfil, gestión de su carrito abierto (`open`), checkout y consulta de sus propias facturas.
- **`admin`:** Todo lo de `client` más CRUD de usuarios (evitando auto-eliminación y bloqueos inseguros sobre el propio admin), creación/edición/desactivación de productos (`include_inactive`), listado/filtrado de carritos y facturas, actualización/eliminación controlada de facturas y registro de devoluciones.

## Endpoints principales (según `flask routes`)

Los endpoints protegidos requieren autenticación por token (`@token_required`) y, cuando aplique, validación de rol (`@role_required("admin")` / `@admin_required`).

### Salud y autenticación
- `GET /health`
- `POST /api/auth/register`
- `POST /api/auth/login`
- `GET /api/auth/me`

### Usuarios (`admin`)
- `GET /api/users`
- `POST /api/users`
- `GET /api/users/<int:user_id>`
- `PATCH` / `PUT /api/users/<int:user_id>`
- `DELETE /api/users/<int:user_id>`

### Productos
- `GET /api/products` — Lista productos activos (o todos con `?include_inactive=true` para `admin`); soporta `?category=`.
- `GET /api/products/<int:product_id>` — Detalle de producto.
- `POST /api/products` — Crea producto (`admin`).
- `PATCH` / `PUT /api/products/<int:product_id>` — Edita producto (`admin`).
- `DELETE /api/products/<int:product_id>` — Desactiva producto (`is_active = False`, `admin`).

### Ventas, carritos, facturas y devoluciones
- `GET /api/sales/carts` — Lista carritos (propios o filtrados por `user_id` si es `admin`).
- `POST /api/sales/carts` — Crea carrito abierto (`409` si ya existe uno).
- `GET /api/sales/carts/current` — Consulta carrito abierto (solo lectura; `404` si no existe).
- `PATCH /api/sales/carts/<int:cart_id>/cancel` — Cancela un carrito abierto.
- `POST /api/sales/carts/items` — Agrega o acumula ítem validando stock.
- `PATCH /api/sales/carts/items/<int:item_id>` — Actualiza cantidad de un ítem.
- `DELETE /api/sales/carts/items/<int:item_id>` — Elimina un ítem del carrito.
- `POST /api/sales/checkout` — Descuenta stock, genera `Invoice` (`paid`) y marca el carrito como `checked_out`.
- `GET /api/sales/invoices` — Lista facturas.
- `GET /api/sales/invoices/<string:invoice_number>` — Consulta factura por número.
- `PATCH` / `PUT /api/sales/invoices/<int:invoice_id>` — Actualiza `billing_address` (no permite modificar `status` manualmente; el estado se gestiona en checkout y devoluciones).
- `DELETE /api/sales/invoices/<int:invoice_id>` — Elimina factura si no tiene devoluciones asociadas (o devuelve `409` si existe `Return`) y restaura stock pendiente.
- `POST /api/sales/invoices/<string:invoice_number>/returns` — Registra devolución parcial o total (`admin`), reintegra stock y actualiza estado.

## Caché con Redis y prevención de N+1

- **Listados de productos (`products:list:*`):** Respetan `CACHE_DEFAULT_TTL` (por defecto `300 s`) y se invalidan al mutar productos, checkout o devoluciones.
- **Detalle de producto (`product:{id}:inactive={0|1}`):** TTL dedicado (por ejemplo `600 s`) para reducir lecturas repetidas manteniendo claves separadas por visibilidad e invalidación en cambios de stock/catálogo.
- **Facturas (`invoice:*` / `invoices:list:*`):** TTL acotado para balancear latencia y frescura, invalidado en checkout, edición, eliminación o devoluciones.
- **Eager loading y lotes:** `selectinload` / `joinedload` en consultas de carritos y facturas, más precarga por lotes con `Product.id.in_(product_ids)`.

## Justificaciones técnicas

- **Snapshot de precios e ítems:** Protege el historial contable frente a cambios futuros en `Product.price`.
- **Restricciones en BD (`CheckConstraint` / `UniqueConstraint`):** Impiden stock/precios negativos, `returned_quantity <= quantity` y duplicados.
- **Capa de servicios (`product_service.py`, `sales_service.py`):** Centraliza validaciones, transacciones e invalidación de caché.
- **Invalidación diferida:** Evita importaciones circulares entre servicios al sincronizar caché tras cambios de stock.

## Configuración y ejecución

1. Copia `.env.example` a `.env` y configura `DATABASE_URL`, `JWT_SECRET_KEY`, `REDIS_URL`, `CACHE_DEFAULT_TTL`, `PORT` y `FLASK_DEBUG`.
2. Levanta PostgreSQL (`5432`) y Redis (`6379`) y crea la base de datos (por ejemplo `pet_ecommerce_db`).
3. Instala dependencias:
   ```powershell
   .\venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
4. Inicializa las tablas en una base de datos vacía arrancando la API una vez (o ejecutando el comando de creación de tablas/migraciones si aplica):
   ```powershell
   .\venv\Scripts\python.exe .\run.py
   ```
   *(Detén el servidor con `Ctrl + C` una vez creadas las tablas).*
5. Crea el primer usuario administrador con los parámetros obligatorios de `cli.py`:
   ```powershell
   $env:PYTHONPATH = "."
   $env:FLASK_APP = "app:create_app"
   flask create-admin --email admin@example.com --password "TuPasswordSeguro123" --name "Admin"
   ```
6. Corre las pruebas y genera el reporte en UTF-8:
   ```powershell
   Remove-Item .\test_report.txt -ErrorAction SilentlyContinue
   $env:PYTHONPATH = "."
   python -m pytest -v --ignore=test_report.txt | Out-File -FilePath .\test_report.txt -Encoding utf8
   ```
   Resultado actual: **11 passed**.