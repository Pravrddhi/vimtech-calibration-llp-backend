# Admin User Management API Contracts

All endpoints require:
```http
Authorization: Bearer <access_token>
Content-Type: application/json
```
and an active user with `must_change_password=false` and the corresponding `user_management.*` Group permission.

---

## 1. List Registered Users (`GET /api/users/`)

**Permission:** `user_management.view_users`

**Query Parameters:**
- `?search=<text>` — partial match on `username`, `email`, `phone_number`
- `?user_type=<code>` — exact `user_type` filter
- `?is_active=true|false|all` — active status filter (omitted returns all)
- `?page=<n>`, `?page_size=<n>` (default `20`, max `100`)

**Response — `200 OK`**
```json
{
  "count": 25,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 25,
      "username": "9876543210",
      "email": "user@example.com",
      "phone_number": "9876543210",
      "user_type": "calibration_engineer",
      "is_active": true,
      "must_change_password": false,
      "date_joined": "2027-01-01T10:00:00Z"
    }
  ]
}
```

---

## 2. User Details (`GET /api/users/{id}/`)

**Permission:** `user_management.view_users`

**Response — `200 OK`**
```json
{
  "id": 25,
  "username": "9876543210",
  "first_name": "",
  "last_name": "",
  "email": "user@example.com",
  "phone_number": "9876543210",
  "user_type": "calibration_engineer",
  "is_active": true,
  "must_change_password": false,
  "date_joined": "2027-01-01T10:00:00Z"
}
```

---

## 3. Update User & Sync Role Group (`PATCH /api/users/{id}/`)

**Permission:** `user_management.update_user`

**Request Body** (all fields optional; do not send `groups`, `is_staff`, `is_superuser`, `password`, `must_change_password`, or `is_active`):
```json
{
  "email": "updated@example.com",
  "phone_number": "9876543210",
  "user_type": "technical_manager"
}
```

**Response — `200 OK`**
```json
{
  "message": "User updated successfully.",
  "user": {
    "id": 25,
    "username": "9876543210",
    "email": "updated@example.com",
    "phone_number": "9876543210",
    "user_type": "technical_manager",
    "is_active": true
  }
}
```

---

## 4. Activate User (`PATCH /api/users/{id}/activate/`)

**Permission:** `user_management.activate_user`

**Request Body:** None

**Response — `200 OK`**
```json
{
  "message": "User activated successfully.",
  "user": {
    "id": 25,
    "is_active": true
  }
}
```

---

## 5. Deactivate User (`PATCH /api/users/{id}/deactivate/`)

**Permission:** `user_management.deactivate_user`

**Request Body:** None

**Response — `200 OK`**
```json
{
  "message": "User deactivated successfully.",
  "user": {
    "id": 25,
    "is_active": false
  }
}
```
*(Blocks self-deactivation and deactivation of the last active Admin; revokes existing access & refresh tokens.)*

---

## 6. Delete User (`DELETE /api/users/{id}/`)

**Permission:** `user_management.delete_user`

**Response — `200 OK`**
- When no historical business/audit references exist (hard delete, audit snapshot preserved):
  ```json
  {
    "message": "User deleted successfully."
  }
  ```
- When historical business/audit references exist (soft-deactivated to preserve records):
  ```json
  {
    "message": "User deactivated to preserve historical business records."
  }
  ```
*(Blocks self-deletion and deletion of the last active Admin.)*

---

## 7. Reset User Password (`POST /api/users/{id}/reset-password/`)

**Permission:** `user_management.reset_user_password`

**Request Body:** `{}`

**Response — `200 OK`**
```json
{
  "message": "User password reset successfully.",
  "user": {
    "id": 25,
    "username": "9876543210",
    "must_change_password": true
  },
  "temporary_password": "<secure_generated_temporary_password>"
}
```
*(Invalidates all prior access and refresh tokens immediately; `temporary_password` is returned once and never stored in plaintext or logged.)*
