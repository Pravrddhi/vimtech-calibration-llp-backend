# Vimtech Calibration LLP Backend — Project Architecture

## 1. Overview & Tech Stack

The Vimtech Calibration LLP backend is a modular **Django REST Framework (DRF)** service providing JWT-based authentication, role-based access control (RBAC), customer master management, and master/reference equipment tracking.

| Layer | Technology / Library | Purpose |
| --- | --- | --- |
| Web Framework | Django (`>=5.2,<5.3`) | Core HTTP handling, ORM, migrations, admin site, auth |
| REST API | Django REST Framework (`>=3.16,<3.17`) | ViewSets, APIViews, serializers, permissions, pagination, throttling |
| Authentication | `djangorestframework-simplejwt` (`>=5.5,<6`) | Stateless Bearer JWT access tokens, rotating & blacklisted refresh tokens |
| API Docs | `drf-spectacular` (`>=0.28,<1`) | OpenAPI 3 schema generation and Swagger UI |
| CORS | `django-cors-headers` (`>=4.7,<5`) | Cross-origin resource sharing for frontend clients |
| Database | Relational DB via env config (`mysqlclient>=2.2,<3`, PostgreSQL/SQLite compatible via `DB_ENGINE`) | Persistent storage with DB-level `CheckConstraint`s |
| Configuration | `python-dotenv` (`>=1.0,<2`) | Environment variable loading from `.env` |

---

## 2. High-Level System Architecture

```mermaid
flowchart TD
    Client["Client Apps (Web / Mobile / Swagger UI)"]

    subgraph Django["Django Application (config)"]
        MW["Middleware Pipeline<br/>Security -> CORS -> Session -> Common -><br/>ApiRequestLoggingMiddleware -> CSRF -> Auth -> Messages -> XFrame"]
        Router["Root URL Router (config/urls.py)"]
        Admin["Django Admin (/admin/)"]
        Docs["drf-spectacular (/api/schema/, /api/docs/)"]
    end

    subgraph Apps["Domain Apps (/api/)"]
        Accounts["accounts<br/>JWT Auth, User Management, Password Change"]
        Customers["customer_master<br/>CustomerViewSet (/api/customers/)"]
        Equipment["master_equipment<br/>MasterEquipmentViewSet (/api/equipment/)"]
        WorkOrders["work_orders<br/>WorkOrderViewSet &amp; WorkOrderEquipmentViewSet (/api/work-orders/)"]
        RolePerms["role_permissions<br/>Django Groups, GroupActionPermission, Audit Log, /api/me/permissions/"]
    end

    subgraph CrossCutting["DRF Cross-Cutting Concerns"]
        JWT["JWTAuthentication (Bearer)"]
        Throttle["ScopedRateThrottle<br/>login: 5/min | user_create: 10/hr | password_change: 5/hr"]
        Perms["Role-Based Permissions<br/>IsAuthenticated, IsApplicationAdmin, CanManage*, CanDeactivate*"]
    end

    subgraph Storage["Persistence & Observability"]
        DB[("Relational Database<br/>(User, Customer, MasterEquipment, Token Blacklist)")]
        Logs["Development Logs (dev_logs/)<br/>api-YYYY-MM-DD.log & app-YYYY-MM-DD.log<br/>(or StreamHandler when DEBUG=False)"]
    end

    Client --> MW
    MW --> Router
    MW -. "DEBUG=True (/api/ metadata)" .-> Logs
    Router --> Admin
    Router --> Docs
    Router --> Accounts
    Router --> Customers
    Router --> Equipment
    Router --> WorkOrders
    Router --> RolePerms

    Accounts --> CrossCutting
    Customers --> CrossCutting
    Equipment --> CrossCutting
    WorkOrders --> CrossCutting
    RolePerms --> CrossCutting

    Accounts --> DB
    Customers --> DB
    Equipment --> DB
    WorkOrders --> DB
    RolePerms --> DB
    Accounts -. "auth/error events" .-> Logs
```

---

## 3. Repository & Module Structure

```text
vimtech-calibration-llp-backend/
├── manage.py                  # Django CLI entry point (sets DJANGO_SETTINGS_MODULE=config.settings)
├── requirements.txt           # Python dependencies
├── config/                    # Project-wide configuration & infrastructure
│   ├── settings.py            # Installed apps, middleware, DB, logging, DRF, SimpleJWT, CORS
│   ├── urls.py                # Root URL routing (/admin/, /api/schema/, /api/docs/, /api/*)
│   ├── middleware.py          # ApiRequestLoggingMiddleware (dev API audit log without bodies/tokens)
│   ├── logging_handlers.py    # DailyFileHandler (writes date-partitioned dev_logs/app-*.log)
│   ├── asgi.py                # ASGI entry point
│   └── wsgi.py                # WSGI entry point
├── accounts/                  # Identity, authentication & user administration
│   ├── models.py              # Custom User model extending AbstractUser with user_type roles
│   ├── serializers.py         # Login, User, AdminUserCreate, UsernameAvailability, ChangePassword
│   ├── permissions.py         # IsApplicationAdmin
│   ├── views.py               # LoginView, AdminUserCreateView, UsernameAvailabilityView, UserDetailsView, ChangePasswordView
│   ├── urls.py                # Auth & user routes + SimpleJWT refresh/verify views
│   ├── admin.py               # CustomUserAdmin exposing user_type
│   └── tests.py               # Authentication & RBAC test suite
├── customer_master/           # Customer master data management
│   ├── models.py              # Customer model with GSTIN/phone CheckConstraints & normalization
│   ├── serializers.py         # CustomerSerializer (GSTIN format, state_code prefix, 10-digit phone)
│   ├── permissions.py         # IsActiveCustomerMasterUser, CanManageCustomers, CanDeactivateCustomers
│   ├── pagination.py          # CustomerPagination (default 20, max 100 via ?page_size=)
│   ├── views.py               # CustomerViewSet (CRUD, search, active filter, soft-delete)
│   ├── urls.py                # DRF DefaultRouter -> /api/customers/
│   ├── admin.py               # CustomerAdmin
│   └── tests.py               # Customer API test suite
├── master_equipment/          # Reference & master calibration equipment registry
│   ├── models.py              # MasterEquipment model with date-order CheckConstraints & trimming
│   ├── serializers.py         # MasterEquipmentSerializer (date order & blank validation)
│   ├── permissions.py         # IsActiveEquipmentUser, CanManageEquipment, CanManageEquipmentStatus
│   ├── pagination.py          # MasterEquipmentPagination (default 20, max 100 via ?page_size=)
│   ├── views.py               # MasterEquipmentViewSet (CRUD, filters, soft-delete, PATCH status action)
│   ├── urls.py                # DRF DefaultRouter -> /api/equipment/
│   ├── admin.py               # MasterEquipmentAdmin
│   └── tests.py               # Master equipment API test suite
├── scripts/
│   └── build_agent_graph.py   # AST parser generating docs/app-graph.json of models/serializers/views/urls
└── docs/
    └── ARCHITECTURE.md        # This architecture document
```

---

## 4. Data Model & Entity Relationships

```mermaid
erDiagram
    USER ||--o{ CUSTOMER : "created_by / updated_by"
    USER ||--o{ MASTER_EQUIPMENT : "created_by / updated_by"
    USER ||--o{ OUTSTANDING_TOKEN : "owns"
    OUTSTANDING_TOKEN ||--o| BLACKLISTED_TOKEN : "revoked via"

    USER {
        bigint id PK
        string username UK
        string password
        string first_name
        string last_name
        string email
        string user_type "admin | technical_manager | calibration_engineer"
        boolean is_staff
        boolean is_superuser
        boolean is_active
    }

    CUSTOMER {
        bigint id PK
        string customer_identification UK
        string customer_name "indexed"
        string address_line_1
        string address_line_2
        string city
        string pin_code
        string state
        string country
        string gst_number UK "15-char Indian GSTIN"
        string state_code "2 chars matching GSTIN[:2]"
        string contact_person_name
        string contact_number "10 numeric digits"
        string email
        string po_number
        bigint created_by_id FK "SET_NULL"
        bigint updated_by_id FK "SET_NULL"
        datetime created_at
        datetime updated_at
        boolean is_active "default=True, indexed"
    }

    MASTER_EQUIPMENT {
        bigint id PK
        string equipment_name "indexed"
        string equipment_id_number "indexed"
        string model_type_make_year
        date receipt_date
        date date_placed_in_service ">= receipt_date"
        string range_size
        string least_count
        text declared_accuracy
        text measurement_uncertainty
        date last_calibration_date
        date calibration_due_date "> last_calibration_date"
        string calibration_from "indexed"
        string calibration_certificate_number "indexed"
        text calibrated_by
        bigint created_by_id FK "SET_NULL"
        bigint updated_by_id FK "SET_NULL"
        datetime created_at
        datetime updated_at
        boolean is_active "default=False, indexed"
    }
```

### Key Domain & Integrity Rules

- **User (`accounts.User`)**: Extends `AbstractUser` (`AUTH_USER_MODEL = "accounts.User"`). Adds `user_type` with default `calibration_engineer`.
- **Customer (`customer_master.Customer`)**:
  - Starts active (`is_active=True`).
  - `save()` normalizes `customer_identification`, `customer_name`, `state_code`, `contact_number` (trimmed) and `gst_number` (uppercased + trimmed).
  - Database `CheckConstraint`s enforce a 10-digit `contact_number`, Indian GSTIN format, and non-blank required text columns.
  - Serializer additionally validates that `state_code` matches the first two characters of `gst_number`.
  - Soft-deleted via `DELETE /api/customers/<id>/` (sets `is_active=False` and updates `updated_by`).
- **Master Equipment (`master_equipment.MasterEquipment`)**:
  - Starts inactive (`is_active=False`) upon creation via API (`perform_create`), requiring explicit admin activation via `PATCH /api/equipment/<id>/status/`.
  - `save()` trims text fields (`equipment_name`, `equipment_id_number`, `model_type_make_year`, `range_size`, `least_count`, `calibration_from`, `calibration_certificate_number`).
  - Database `CheckConstraint`s and serializer validation enforce `date_placed_in_service >= receipt_date` and `calibration_due_date > last_calibration_date`.
  - Soft-deleted via `DELETE /api/equipment/<id>/` (sets `is_active=False` and updates `updated_by`).

---

## 5. Authentication & Security Architecture

### JWT Configuration (`SIMPLE_JWT`)

- **Access Token Lifetime:** 30 minutes
- **Refresh Token Lifetime:** 1 day
- **Refresh Rotation:** Enabled (`ROTATE_REFRESH_TOKENS = True`)
- **Blacklist After Rotation:** Enabled (`BLACKLIST_AFTER_ROTATION = True` via `rest_framework_simplejwt.token_blacklist`)
- **Auth Header:** `Authorization: Bearer <access_token>`
- **Custom Claims:** `RefreshToken.for_user(user)` embeds `user_type` and `username`.

### Login & Password Change Flows

```mermaid
sequenceDiagram
    participant C as Client
    participant L as LoginView (/api/login/)
    participant CP as ChangePasswordView (/api/userdetails/change-password/)
    participant Auth as Django Auth & SimpleJWT
    participant DB as Database

    Note over C,DB: Authentication Flow (Throttled: 5/minute)
    C->>L: POST {username, password}
    L->>Auth: authenticate(username, password)
    Auth-->>L: User or None
    alt Invalid credentials
        L-->>C: 401 Unauthorized
    else Valid user (role read from DB user_type)
        L->>Auth: RefreshToken.for_user(user) + custom claims
        L-->>C: 200 OK {message, user, access, refresh}
    end

    Note over C,DB: Password Change Flow (Throttled: 5/hour)
    C->>CP: POST {current_password, new_password} (Bearer JWT)
    CP->>CP: Validate current_password & Django password policy
    CP->>DB: transaction.atomic(): save password + update_session_auth_hash
    CP->>DB: Blacklist all OutstandingToken records for user
    CP-->>C: 200 OK {message: "Password updated successfully."}
```

### Role-Based Access Control (RBAC) Matrix

| Capability / Endpoint | Superuser (`admin`) | Admin (`user_type=admin`, `is_staff=True`) | Technical Manager | Calibration Engineer | Unauthenticated |
| --- | :---: | :---: | :---: | :---: | :---: |
| `GET /api/schema/`, `/api/docs/` | Allow | Allow | Allow | Allow | Allow |
| `POST /api/login/`, `/api/token/refresh/`, `/api/token/verify/` | Allow | Allow | Allow | Allow | Allow |
| `GET /api/userdetails/`, `POST /api/userdetails/change-password/` | Allow | Allow | Allow | Allow | Deny (401) |
| `GET /api/users/check-username/` | Allow | Allow | Deny (403) | Deny (403) | Deny (401) |
| `POST /api/users/` (non-admin role) | Allow | Allow | Deny (403) | Deny (403) | Deny (401) |
| `POST /api/users/` (`user_type=admin`) | Allow | Deny (403) | Deny (403) | Deny (403) | Deny (401) |
| `GET /api/customers/`, `/api/customers/<id>/` | Allow* | Allow* | Allow* | Allow* | Deny (401) |
| `POST/PUT/PATCH /api/customers/` | Allow* | Allow* | Allow* | Deny (403) | Deny (401) |
| `DELETE /api/customers/<id>/` (deactivate) | Allow* | Allow* | Deny (403) | Deny (403) | Deny (401) |
| `GET /api/equipment/`, `/api/equipment/<id>/` | Allow* | Allow* | Allow* | Allow* | Deny (401) |
| `POST/PUT/PATCH /api/equipment/` | Allow* | Allow* | Allow* | Deny (403) | Deny (401) |
| `PATCH /api/equipment/<id>/status/`, `DELETE /api/equipment/<id>/` | Allow* | Allow* | Deny (403) | Deny (403) | Deny (401) |

*\*Requires `user.is_active == True` (`IsActiveCustomerMasterUser` / `IsActiveEquipmentUser`).*

---

## 6. API Surface Summary

| Domain | Method | Endpoint | Purpose | Query / Filter Features |
| --- | --- | --- | --- | --- |
| Docs | `GET` | `/api/schema/` | OpenAPI 3 schema | — |
| Docs | `GET` | `/api/docs/` | Interactive Swagger UI | — |
| Auth | `POST` | `/api/login/` | Authenticate & issue JWT pair | — |
| Auth | `POST` | `/api/token/refresh/` | Rotate refresh token | — |
| Auth | `POST` | `/api/token/verify/` | Verify submitted JWT | — |
| Users | `GET` | `/api/users/check-username/` | Check username availability | `?username=<username>` |
| Users | `POST` | `/api/users/` | Create user account (admin only) | — |
| Users | `GET` | `/api/userdetails/` | Authenticated user profile | — |
| Users | `POST` | `/api/userdetails/change-password/` | Update password & revoke tokens | — |
| Customers | `GET` | `/api/customers/` | List customers | `?search=` (`customer_name`), `?is_active=true\|false\|all` (default `true`), `?page=`, `?page_size=` (default 20, max 100) |
| Customers | `POST` | `/api/customers/` | Create customer | — |
| Customers | `GET` / `PUT` / `PATCH` | `/api/customers/<id>/` | Retrieve or update customer | — |
| Customers | `DELETE` | `/api/customers/<id>/` | Soft-deactivate customer | — |
| Equipment | `GET` | `/api/equipment/` | List master equipment | `?search=` (`equipment_name`, `equipment_id_number`, `model_type_make_year`, `calibration_certificate_number`, `calibration_from`), `?is_active=true\|false\|all`, `?equipment_name=`, `?calibration_from=`, `?calibration_due_date=`, `?page=`, `?page_size=` |
| Equipment | `POST` | `/api/equipment/` | Create equipment (`is_active=False`) | — |
| Equipment | `GET` / `PUT` / `PATCH` | `/api/equipment/<id>/` | Retrieve or update equipment | — |
| Equipment | `PATCH` | `/api/equipment/<id>/status/` | Toggle `is_active` (admin only) | JSON body `{"is_active": true\|false}` |
| Equipment | `DELETE` | `/api/equipment/<id>/` | Soft-deactivate equipment | — |
| Work Orders | `GET` | `/api/work-orders/` | List work orders | `?search=`, `?status=`, `?customer=`, `?challan_date=`, `?receipt_date=`, `?is_active=`, `?page=`, `?page_size=` |
| Work Orders | `POST` | `/api/work-orders/` | Create work order + nested equipment | Atomic transaction |
| Work Orders | `GET` / `PUT` / `PATCH` | `/api/work-orders/<id>/` | Retrieve or update work order | — |
| Work Orders | `DELETE` | `/api/work-orders/<id>/` | Soft-deactivate work order (admin only) | — |
| Work Orders | `GET` / `POST` | `/api/work-orders/<id>/equipment/` | List or add work order equipment | `?search=`, `?is_active=`, `?page=`, `?page_size=` |
| Work Orders | `GET` / `PUT` / `PATCH` / `DELETE` | `/api/work-orders/<id>/equipment/<equipment_id>/` | Retrieve, update, or soft-delete entry | — |
| Permissions | `GET` | `/api/me/permissions/` | Current user's DB-backed module/action permissions | — |

---

## 7. Request Processing, Logging & Observability

1. **Request Metadata Audit (`config.middleware.ApiRequestLoggingMiddleware`)**:
   - Active when `settings.DEBUG` is `True` and `request.path.startswith("/api/")`.
   - Appends JSON lines to `dev_logs/api-YYYY-MM-DD.log` containing `timestamp`, `method`, `path`, `user_id`, `status_code`, `duration_ms`, `request_content_type`, and `response_content_type`.
   - Deliberately omits query strings, request/response bodies, and `Authorization` headers to protect credentials and JWTs.
   - Emits error logs via logger `config` on non-200 responses and unhandled exceptions.
2. **Application Event Logging (`config.logging_handlers.DailyFileHandler`)**:
   - Loggers `accounts` and `config` log at `INFO` level.
   - Writes to `dev_logs/app-YYYY-MM-DD.log` when `DJANGO_DEBUG=True`, and switches to `logging.StreamHandler` (console stdout/stderr) when `DJANGO_DEBUG=False`.
3. **Database Query Logging**:
   - Controlled by `DATABASE_QUERY_LOGGING = DEBUG and DB_QUERY_LOGGING in {"true", "1", "yes"}`; sets `django.db.backends` logger to `DEBUG` (otherwise `WARNING`).

---

## 8. Configuration & Environment Variables

Settings in `config/settings.py` load `.env` from `BASE_DIR` via `python-dotenv` (`override=False`):

| Variable | Required | Default | Notes |
| --- | --- | --- | --- |
| `DJANGO_DEBUG` | No | `True` | Enables dev file logging and local secret fallback |
| `DJANGO_SECRET_KEY` | Yes in prod | Local fallback when `DEBUG=True` | Raises `ImproperlyConfigured` if missing when `DJANGO_DEBUG=False` |
| `DJANGO_ALLOWED_HOSTS` | No | `localhost,127.0.0.1` | Comma-separated hostnames |
| `DB_ENGINE` | Yes | — | Django database backend engine |
| `DB_NAME` | Yes | — | Database name |
| `DB_USER` | Yes | — | Database user |
| `DB_PASSWORD` | Yes | — | Database password |
| `DB_HOST` | Yes | — | Database host |
| `DB_PORT` | Yes | — | Database port |
| `DB_QUERY_LOGGING` | No | `false` | Logs SQL queries to console when `DJANGO_DEBUG=True` |
| `CORS_ALLOWED_ORIGINS` | No | `http://localhost:3000,http://localhost:8081` | Comma-separated allowed frontend origins |
