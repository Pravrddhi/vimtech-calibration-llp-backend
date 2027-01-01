# User Registration & First-Login Password Setup API Contracts

## 1. Get Available User Types (`GET /api/users/user-types/`)

Requires `Authorization: Bearer <access_token>` and `user_management.create_user` permission.

### Response — `200 OK`

```json
{
  "user_types": [
    {"code": "admin", "name": "Admin"},
    {"code": "technical_manager", "name": "Technical Manager"},
    {"code": "calibration_engineer", "name": "Calibration Engineer"}
  ]
}
```

- Returns only active `UserTypeConfig` entries ordered by `sort_order`.

---

## 2. Admin Create User (`POST /api/users/`)

Requires `Authorization: Bearer <access_token>` and `user_management.create_user` permission (`Admin` Django Group by default) with `must_change_password=false`.

### Request Body

```json
{
  "username": "9876543210",
  "email": "user@example.com",
  "phone_number": "9876543210",
  "user_type": "calibration_engineer"
}
```

- `user_type` is required and must match an active `UserTypeConfig.code` returned by `GET /api/users/user-types/`.
- Invalid or inactive `user_type` returns `400 Bad Request`: `{"user_type": ["Invalid or inactive user type."]}`.
- Do **not** send `password`, `groups`, `is_staff`, `is_superuser`, or `must_change_password`; any such fields are ignored.
- `phone_number` must be a 10-digit numeric string (`^[0-9]{10}$`).
- `email` must be a valid unique email (case-insensitive).

### Response — `201 Created`

```json
{
  "message": "User created successfully.",
  "user": {
    "id": 25,
    "username": "9876543210",
    "first_name": "",
    "last_name": "",
    "email": "user@example.com",
    "phone_number": "9876543210",
    "user_type": "calibration_engineer",
    "is_staff": false,
    "is_active": true,
    "must_change_password": true
  },
  "temporary_password": "<secure_generated_temporary_password>"
}
```

- `temporary_password` is returned **once** on creation and is never stored in plaintext, logged, or returned again.
- The backend assigns the matching Django Group (`Admin`, `Technical Manager`, or `Calibration Engineer`) atomically inside the same database transaction.

---

## 2. Login (`POST /api/login/`)

### Request Body

```json
{
  "username": "9876543210",
  "password": "<temporary_or_permanent_password>"
}
```

### Response — `200 OK`

```json
{
  "message": "Login successful.",
  "user": {
    "id": 25,
    "username": "9876543210",
    "first_name": "",
    "last_name": "",
    "email": "user@example.com",
    "phone_number": "9876543210",
    "user_type": "calibration_engineer",
    "is_staff": false,
    "is_active": true,
    "must_change_password": true
  },
  "access": "<access_token>",
  "refresh": "<refresh_token>",
  "must_change_password": true
}
```

- When `must_change_password` is `true`, all protected business APIs and `GET /api/me/permissions/` return `403 Forbidden` (`{"detail": "Password change is required before accessing this resource."}`) until password setup is completed.

---

## 3. First-Login Password Setup (`POST /api/accounts/change-password/`)

Requires `Authorization: Bearer <access_token>` from login.

### Request Body

```json
{
  "new_password": "NewSecurePassword123!",
  "confirm_password": "NewSecurePassword123!"
}
```

### Response — `200 OK`

```json
{
  "message": "Password updated successfully.",
  "must_change_password": false,
  "access": "<fresh_access_token>",
  "refresh": "<fresh_refresh_token>"
}
```

- Sets the new hashed password, sets `must_change_password=false`, blacklists all pre-setup refresh tokens, and issues a fresh JWT pair (`access`, `refresh`) that the frontend should store before calling `GET /api/me/permissions/`.
- Stale pre-setup access tokens remain blocked (`403 Forbidden`) even after setup completes.
