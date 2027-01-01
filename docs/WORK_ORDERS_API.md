# Work Orders API Contracts

All endpoints require JWT Bearer authentication (`Authorization: Bearer <access_token>`) and an active user (`is_active=True`).

- **Read (`GET`)**: `admin`, `technical_manager`, `calibration_engineer`
- **Create / Update (`POST`, `PUT`, `PATCH`)**: `admin`, `technical_manager`
- **Soft Delete (`DELETE`)**: `admin` only

Dates use ISO 8601 format (`YYYY-MM-DD`).

---

## 1. Authentication (`POST /api/login/`)

Role selection is not accepted from clients; the authenticated user's role is always read from the database.

### Request

```json
{
  "username": "9876543210",
  "password": "password"
}
```

### Response (`200 OK`)

```json
{
  "message": "Login successful.",
  "user": {
    "id": 1,
    "username": "9876543210",
    "first_name": "",
    "last_name": "",
    "email": "",
    "user_type": "technical_manager",
    "is_staff": false,
    "is_active": true
  },
  "access": "<access_token>",
  "refresh": "<refresh_token>"
}
```

---

## 2. Work Orders (`/api/work-orders/`)

### Create Work Order (`POST /api/work-orders/`)

- Creates the `WorkOrder` and nested `equipment_items` inside an atomic database transaction.
- Customer snapshot fields (`certificate_customer_name`, `billing_customer_name`, `customer_address_line_1`, `customer_address_line_2`, `work_order_customer_name`, `work_order_address_line_1`, `work_order_address_line_2`) default to the selected `customer` when omitted, and can be overridden independently.
- Equipment snapshot fields (`equipment_name`, `id_number`, `make_model`, `range_size_capacity`, `least_count_step`, `grade_accuracy`, `measurement_uncertainty`, `equipment_certificate_name`) default to the selected `master_equipment` when omitted, and can be overridden independently.
- `status` defaults to `"open"`. When `status` is `"open"` or `"completed"`, `len(equipment_items)` must equal `quantity`. When `status` is `"draft"`, `len(equipment_items) <= quantity` is allowed.

#### Request

```json
{
  "customer": 1,
  "certificate_customer_name": "Achal Industries",
  "billing_customer_name": "Achal Industries",
  "customer_address_line_1": "MIDC, Chinchwad",
  "customer_address_line_2": "Pune - 411019",
  "work_order_customer_name": "Achal Industries",
  "work_order_address_line_1": "MIDC, Chinchwad",
  "work_order_address_line_2": "Pune - 411019",
  "vo_number": "VO-2027-001",
  "challan_number": "Challan No 1878",
  "challan_date": "2027-01-01",
  "receipt_date": "2027-01-04",
  "quantity": 2,
  "received_by": "Geetanjali Bagale",
  "through_required_in_certificate": false,
  "remarks": "",
  "equipment_items": [
    {
      "master_equipment": 1,
      "equipment_certificate_name": "THREAD PLUG GAUGE 0-0",
      "equipment_reference_code": "277-9",
      "equipment_name": "THREAD PLUG GAUGE",
      "range_size_capacity": "1 1/4\" - 8 UN - 2B",
      "least_count_step": "",
      "range_tolerance_details": "1 1/4\" - 8 UN - 2B",
      "least_count_step_details": "",
      "grade_accuracy": "",
      "quantity": 1,
      "id_number": "31107",
      "serial_number": "SG939SG941",
      "make_model": "SIZE MASTERS",
      "work_order_number": "277-9",
      "calibration_requirement": "C",
      "frequency_months": 240,
      "delivery_commitment_date": "2027-12-30",
      "part_number": "",
      "part_name": "",
      "drawing_number": "",
      "department": "",
      "condition_at_receipt": "Visually ok",
      "additional_information": "",
      "source_customer": ""
    }
  ]
}
```

#### Response (`201 Created`)

```json
{
  "id": 1,
  "customer": 1,
  "certificate_customer_name": "Achal Industries",
  "billing_customer_name": "Achal Industries",
  "customer_address_line_1": "MIDC, Chinchwad",
  "customer_address_line_2": "Pune - 411019",
  "work_order_customer_name": "Achal Industries",
  "work_order_address_line_1": "MIDC, Chinchwad",
  "work_order_address_line_2": "Pune - 411019",
  "vo_number": "VO-2027-001",
  "challan_number": "Challan No 1878",
  "challan_date": "2027-01-01",
  "receipt_date": "2027-01-04",
  "quantity": 2,
  "received_by": "Geetanjali Bagale",
  "through_required_in_certificate": false,
  "remarks": "",
  "status": "open",
  "equipment_items": [
    {
      "id": 1,
      "work_order": 1,
      "master_equipment": 1,
      "equipment_certificate_name": "THREAD PLUG GAUGE 0-0",
      "equipment_reference_code": "277-9",
      "equipment_name": "THREAD PLUG GAUGE",
      "range_size_capacity": "1 1/4\" - 8 UN - 2B",
      "least_count_step": "",
      "range_tolerance_details": "1 1/4\" - 8 UN - 2B",
      "least_count_step_details": "",
      "grade_accuracy": "",
      "measurement_uncertainty": "±0.005 mm",
      "quantity": 1,
      "id_number": "31107",
      "serial_number": "SG939SG941",
      "make_model": "SIZE MASTERS",
      "work_order_number": "277-9",
      "calibration_requirement": "C",
      "frequency_months": 240,
      "delivery_commitment_date": "2027-12-30",
      "part_number": "",
      "part_name": "",
      "drawing_number": "",
      "department": "",
      "condition_at_receipt": "Visually ok",
      "additional_information": "",
      "source_customer": "",
      "created_by": 2,
      "updated_by": 2,
      "created_at": "2027-01-01T05:20:00Z",
      "updated_at": "2027-01-01T05:20:00Z",
      "is_active": true
    }
  ],
  "equipment_count": 2,
  "created_by": 2,
  "updated_by": 2,
  "created_at": "2027-01-01T05:20:00Z",
  "updated_at": "2027-01-01T05:20:00Z",
  "is_active": true
}
```

### List Work Orders (`GET /api/work-orders/`)

- Paginated (`20` per page by default, up to `100` via `?page_size=`).
- Query parameters:
  - `?search=<text>` (case-insensitive search across customer snapshot names, `customer__customer_name`, `challan_number`, `vo_number`)
  - `?is_active=true|false|all` (defaults to `true`)
  - `?status=draft|open|completed|cancelled`
  - `?customer=<customer_id>`
  - `?challan_date=YYYY-MM-DD`
  - `?receipt_date=YYYY-MM-DD`

### Retrieve / Update / Soft-Delete Work Order

- `GET /api/work-orders/{id}/` — Returns the work order object including active `equipment_items` and `equipment_count`.
- `PUT / PATCH /api/work-orders/{id}/` — Updates work order fields and `status` (validates `quantity >= active_count`, and requires `active_count == quantity` when transitioning to `open` or `completed`).
- `DELETE /api/work-orders/{id}/` — Soft-deletes (`is_active=False`), returning `204 No Content`.

---

## 3. Work Order Equipment (`/api/work-orders/{id}/equipment/`)

- `GET /api/work-orders/{id}/equipment/` — Paginated list of equipment entries for Work Order `{id}`. Supports `?search=`, `?is_active=true|false|all`, `?page=`, `?page_size=`.
- `POST /api/work-orders/{id}/equipment/` — Adds an equipment entry atomically (locks parent Work Order row, rejects if `active_count >= work_order.quantity` or Work Order is inactive/completed/cancelled).
- `GET /api/work-orders/{id}/equipment/{equipment_id}/` — Retrieve single equipment entry.
- `PUT / PATCH /api/work-orders/{id}/equipment/{equipment_id}/` — Update equipment entry.
- `DELETE /api/work-orders/{id}/equipment/{equipment_id}/` — Soft-delete equipment entry (`is_active=False`), returning `204 No Content`.
