# Centralized Group & Action Permissions Guide

## 1. Overview

Authorization is controlled by database-backed records in the `role_permissions` app using **Django Groups (`auth.Group`)** as the role layer:

- `Admin`
- `Technical Manager`
- `Calibration Engineer`

Models in `role_permissions`:
- `AppModule` (`role_permissions_appmodule`) — application module registry
- `AppAction` (`role_permissions_appaction`) — module-scoped action registry
- `GroupActionPermission` (`role_permissions_groupactionpermission`) — `(group, action) -> is_allowed`
- `PermissionChangeLog` (`role_permissions_permissionchangelog`) — immutable read-only audit trail

`User.user_type` is preserved on `accounts.User` for login/profile API compatibility and display, **but authorization decisions evaluate only the user's Django Group memberships** (union of allows across groups; missing mapping or inactive user/module/action = deny).

Permissions are managed exclusively through **Django Admin** (restricted to trusted Django staff/superusers with model permissions).

---

## 2. Frontend Permissions API

### `GET /api/me/permissions/`

Requires `Authorization: Bearer <access_token>` and an active user (`is_active=True`).

#### Example Response (`200 OK`)

```json
{
  "user": {
    "id": 2,
    "username": "9876543210",
    "user_type": "technical_manager"
  },
  "permissions": {
    "dashboard": {
      "view_dashboard": true
    },
    "user_management": {
      "view_profile": true,
      "create_user": false
    },
    "customer_master": {
      "view_customer": true,
      "create_customer": false,
      "update_customer": true,
      "delete_customer": false
    },
    "master_equipment": {
      "view_equipment": true,
      "create_equipment": false,
      "update_equipment": true,
      "delete_equipment": false,
      "activate_equipment": false,
      "deactivate_equipment": false
    },
    "work_orders": {
      "view_work_order": true,
      "create_work_order": false,
      "update_work_order": true,
      "delete_work_order": false,
      "view_equipment": true,
      "add_equipment": false,
      "update_equipment": true,
      "delete_equipment": false
    }
  }
}
```

#### Error Responses

- `401 Unauthorized`: `{"detail": "Authentication credentials were not provided."}`
- `403 Forbidden` (inactive user): `{"detail": "An active authenticated user is required."}`
- `403 Forbidden` (missing/denied action on protected endpoint): `{"detail": "You do not have permission to perform this action."}`

### Inactive / Missing Rules

- Unmapped `(group, action)` → `false` (denied).
- User with no Django Group → all actions `false` (denied).
- `AppAction.is_active = False` → action key omitted from `/api/me/permissions/` and denied (`403`) on API calls.
- `AppModule.is_active = False` → entire module key omitted from `/api/me/permissions/` and denied (`403`) on API calls.

---

## 3. Canonical Module & Action Codes

| Module Code | Action Code | Action Type | `Admin` (Seed) | `Technical Manager` (Seed) | `Calibration Engineer` (Seed) | Enforced Endpoint(s) |
| --- | --- | --- | :---: | :---: | :---: | --- |
| `dashboard` | `view_dashboard` | `view` | `true` | `true` | `true` | Frontend dashboard navigation |
| `user_management` | `view_profile` | `view` | `true` | `true` | `true` | `GET /api/userdetails/` |
| `user_management` | `create_user` | `create` | `true` | `false` | `false` | `POST /api/users/`, `GET /api/users/user-types/`, `GET /api/users/check-username/` |
| `user_management` | `view_users` | `view` | `true` | `false` | `false` | `GET /api/users/`, `GET /api/users/<id>/` |
| `user_management` | `update_user` | `update` | `true` | `false` | `false` | `PATCH /api/users/<id>/` |
| `user_management` | `activate_user` | `activate` | `true` | `false` | `false` | `PATCH /api/users/<id>/activate/` |
| `user_management` | `deactivate_user` | `deactivate` | `true` | `false` | `false` | `PATCH /api/users/<id>/deactivate/` |
| `user_management` | `delete_user` | `delete` | `true` | `false` | `false` | `DELETE /api/users/<id>/` |
| `user_management` | `reset_user_password` | `custom` | `true` | `false` | `false` | `POST /api/users/<id>/reset-password/` |
| `customer_master` | `view_customer` | `view` | `true` | `true` | `true` | `GET /api/customers/`, `GET /api/customers/<id>/` |
| `customer_master` | `create_customer` | `create` | `true` | `false` | `false` | `POST /api/customers/` |
| `customer_master` | `update_customer` | `update` | `true` | `true` | `false` | `PUT` / `PATCH /api/customers/<id>/` |
| `customer_master` | `delete_customer` | `delete` | `true` | `false` | `false` | `DELETE /api/customers/<id>/` |
| `master_equipment` | `view_equipment` | `view` | `true` | `true` | `true` | `GET /api/equipment/`, `GET /api/equipment/<id>/` |
| `master_equipment` | `create_equipment` | `create` | `true` | `false` | `false` | `POST /api/equipment/` |
| `master_equipment` | `update_equipment` | `update` | `true` | `true` | `false` | `PUT` / `PATCH /api/equipment/<id>/` |
| `master_equipment` | `delete_equipment` | `delete` | `true` | `false` | `false` | `DELETE /api/equipment/<id>/` |
| `master_equipment` | `activate_equipment` | `activate` | `true` | `false` | `false` | `PATCH /api/equipment/<id>/status/` (`is_active: true`) |
| `master_equipment` | `deactivate_equipment` | `deactivate` | `true` | `false` | `false` | `PATCH /api/equipment/<id>/status/` (`is_active: false`) |
| `work_orders` | `view_work_order` | `view` | `true` | `true` | `true` | `GET /api/work-orders/`, `GET /api/work-orders/<id>/` |
| `work_orders` | `create_work_order` | `create` | `true` | `false` | `false` | `POST /api/work-orders/` |
| `work_orders` | `update_work_order` | `update` | `true` | `true` | `false` | `PUT` / `PATCH /api/work-orders/<id>/` |
| `work_orders` | `delete_work_order` | `delete` | `true` | `false` | `false` | `DELETE /api/work-orders/<id>/` |
| `work_orders` | `view_equipment` | `view` | `true` | `true` | `true` | `GET /api/work-orders/<id>/equipment/`, `GET .../equipment/<eq_id>/` |
| `work_orders` | `add_equipment` | `create` | `true` | `false` | `false` | `POST /api/work-orders/<id>/equipment/` |
| `work_orders` | `update_equipment` | `update` | `true` | `true` | `false` | `PUT` / `PATCH /api/work-orders/<id>/equipment/<eq_id>/` |
| `work_orders` | `delete_equipment` | `delete` | `true` | `false` | `false` | `DELETE /api/work-orders/<id>/equipment/<eq_id>/` |

---

## 4. Seeding & Idempotency

Initial groups, modules, actions, default permissions, and existing user group memberships are seeded by migration `role_permissions/migrations/0002_seed_groups_and_permissions.py` and can be re-run idempotently without overwriting admin edits via:

```bash
python manage.py seed_role_permissions
```
