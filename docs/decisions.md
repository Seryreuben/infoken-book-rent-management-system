# Design Decisions

Decisions made during implementation where the Developer Documentation left details unspecified.

## News (`src/backend/news/`, Section 6.6 & FR-13)

1. **`published_at` lifecycle**
   - When a post is created with `is_published=True`, `published_at` is set to `timezone.now()`.
   - When a draft post is updated to `is_published=True`, `published_at` is set to `timezone.now()`.
   - When an already published post is edited while remaining `is_published=True`, the original `published_at` value is preserved.
   - When a published post is updated to `is_published=False` (unpublished), `published_at` is reset to `null`.

2. **`is_published` default on `POST /api/v1/news/`**
   - `is_published` is optional in the create request body and defaults to `False` (saved as a draft until explicitly published).

## Cash Refunds (`src/backend/payments/`, Section 2.2)

- Added a separate `Refund` model (`payment` OneToOne, `amount`, `refunded_by`, `note`, `refunded_at`) so the original `SUCCESS` online `Payment` row remains unchanged for audit history and `Payment.status` values stay identical to Section 5.1.
- Endpoint: `POST /api/v1/payments/{id}/refund/` (`LENDER` or `ADMIN`). Only allowed for `ONLINE` + `SUCCESS` payments whose rental is `CANCELLED` or `EXPIRED`, and only once per payment (`409 INVALID_STATUS` otherwise).
- `get_amount_paid(rental)` excludes refunded payments so fee calculations stay accurate.

