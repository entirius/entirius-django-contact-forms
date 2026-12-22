# Changelog

## 4.2.2 — 2026-12-22

### Fixed

- Viewing the booking calendar no longer spends the booking limit. The slot list and the booking shared 10 requests an
  hour per key and client address, so a few calendar refreshes, or a few people in one office, blocked the booking. The
  slot list has its own scope `contact_forms_booking_slots` (120/hour) and per-key ceiling
  `contact_forms_booking_slots_token` (2400/hour). Booking stays at 10/hour, ceiling 200/hour.
- A service that raised `contact_forms_booking` to make room for calendar views can lower it again.

## 4.2.1 — 2026-11-29

### Changed

- The OpenAPI examples of channel identifiers read `example-store`, a neutral name.

## 4.2.0 — 2026-11-29

- `CONTACT_FORMS_V1_ENABLED` (default `True`, no change for existing installations): `False` turns off the v1
  submit endpoints, which then answer 404 before the key check. For services whose widgets submit through v2 only.
- Attachments: allowed file types are configurable and checked before the submission is stored.
  `FORMS_ALLOWED_ATTACHMENT_EXTENSIONS` lists them (default pdf, txt, csv, jpg, jpeg, png, gif, webp, heic, doc,
  docx, xls, xlsx, odt, ods); the last extension of the file name counts, case-insensitive, and a type with a known
  file signature must start with it. Count, size and type are checked on v2 and v1 before anything is written: a
  refused file answers 400 with no submission, no attachment and no notification. The submission and its files are
  stored in one transaction.
- `Channel.accepts_attachments` (default on): off, a submission carrying any file is refused with 400. Migration
  `0015`.
- Behaviour change: only listed types are accepted. A service whose forms take other types adds them to
  `FORMS_ALLOWED_ATTACHMENT_EXTENSIONS`. v1 answers the new refusals with codes `4012` (type) and `4013` (channel
  takes no attachments).
- The v2 public submit answers validation errors in the v2 format (`error: VALIDATION_ERROR`, `message`, `debug_id`,
  `details[]` with `field`, `location`, `issue`, `description`), like the public booking routes. The admin
  notification config create and PATCH do the same. Before, the 400 body was `{"detail": [...]}` with Pydantic's own
  error entries (`type`, `loc`, `msg`, `input`, `url`).

## 4.1.2 — 2026-11-04

- Security: no exception text reaches a v2 response (CodeQL `py/stack-trace-exposure`). The admin list filters
  (submissions, leads, offline conversions, bookings) and the public booking routes raise, and the v2 handler answers
  with its envelope: a refusal the module wrote (`ClientError`: an unknown filter value, an invalid or taken slot)
  keeps its message, anything else is the generic 500 with a `debug_id`. Before, any `ValueError` from below a list
  service came back as a 400 with its text, and an impossible date in `?date_from` with Python's own message.
- Behaviour change: those 400 / 409 bodies are the v2 envelope (`error`, `message`, `debug_id`, `details[]`) instead
  of `{"detail": ...}`; the reason is in `details[0].description` (409: `message`, `error: SLOT_UNAVAILABLE`). Public
  booking routes answer `Bookings are not available for this channel.` when bookings are off, without naming
  `ContactFormsSettings` / `BookingConfig`.
- CI: the workflow token is read-only (`permissions: contents: read`).

## 4.1.1 — 2026-10-29

- Security: throttle buckets without django-access are per key + client IP, under a per-key ceiling (the scopes
  `<scope>_token` that the access path already used), like the access path. Before, one bucket per key let anyone
  holding the public widget key lock the shop's form out for every visitor. The booking routes, per client IP only
  before, get the same two layers.
- Security: the client IP comes from `django_utils.api.client_ip.get_client_ip`: `settings.CLIENT_IP_HEADER` (e.g.
  `HTTP_CF_CONNECTING_IP`) when set, else DRF `get_ident` (trusts `X-Forwarded-For` unless `NUM_PROXIES` is set). A
  service behind a proxy should set one of them. Needs `entirius-django-utils>=2.4.1`.
- Behaviour change: lower defaults for a public unauthenticated form. `FORMS_MAX_ATTACHMENT_COUNT` 10 -> 3,
  `FORMS_MAX_ATTACHMENT_MB_SIZE` 50 -> 10 (total per submission), `FORMS_MAX_JSON_MB_SIZE` 50 -> 1 (attachments are
  multipart files, not inline in the JSON). Override in settings if a service needs more.
- Throttle scopes unchanged (rates and fallbacks as in 4.1.0); cache key names changed, so counters restart on upgrade.

## 4.1.0 — 2026-10-27

- The admin notification and the client copy carry a readable submission body. `form_body` is text, one
  `Label: value` line per field (keys humanised, `order_number` → `Order number`; booleans `yes` / `no`, lists and
  dicts as indented JSON; a multi-line value starts on its own line), instead of the raw body dict.
  `form_body_rows` carries the same fields as `BodyRow(label, value)` for templates that render a table
  (`utils/email_body.body_text` / `body_rows`).
- The email context carries `form_id` (the submission id), which django-email substitutes for `<contact_form_id>`
  in the notification subject, so every submission gets its own mail thread.
- Both need django-email 4.3.0 to show: older versions print `form_body` in their `<pre>` block, ignore
  `form_body_rows` and copy a subject holding `<contact_form_id>` verbatim. The `email` extra still allows
  `entirius-django-email>=4.0.1`.

## 4.0.0 — 2026-10-12

- Access: the module declares its own access areas on its AppConfig and its admin views (copied from the
  entirius-django-access defaults; behaviour unchanged).
- Keys verified by django-access when installed: v1 `@channel_view` (scope `contact_forms.submit` or
  `contact_forms.booking`, as today) and v2 `APIKeyAuthentication` / `BookingAPIKeyAuthentication` (their own scope)
  check access tokens through `verify_api_key`, channel pin included, never the `APIKey` table. `request.auth` stays
  the `Channel`. Without django-access nothing changes. `forms-generate-api-key` then refuses and names
  `access_token create`; the key admin becomes read-only.
- Throttles never put key material in a cache key: without django-access the per-key bucket is named by a SHA-256
  prefix of the key. With django-access the public routes bucket per token + client address, under a per-token
  ceiling (scopes `contact_forms_submit_token`, `contact_forms_form_types_token`, `contact_forms_booking_token`;
  unconfigured 20 × the class fallback rate), so one visitor holding the public key cannot silence the form for all.
- The key admin shows only the last four characters of a key.
- v1 `contact_form/` and `contact_form/<type_id>/` get the same kind of throttle as v2 submit, in buckets of their
  own (`contact_forms_submit_v1`, ceiling `contact_forms_submit_v1_token`): 429 with `Retry-After` once spent. They create state and send mail, and accept booking keys.
- OpenAPI: explicit tags on the custom lead actions (`transition`, `summary` → `Leads`) and on the offline-conversion
  `retry` (`Offline Conversions`), which fell back to the default tag; the pagination example uses
  `https://api.example.com`. Metadata only.
- OpenAPI: the `channel_idx` path parameter of the public booking operations is described. Metadata only.

## 3.0.0 — 2026-07-31

- Initial public release: channel-scoped contact form submissions with JSON
  body storage, API-key authentication, and a per-type/slug notification
  config system.
- Form types: per-channel `FormType` catalog with public and admin endpoints;
  submissions are normalized against the catalog and routed by resolved type.
- Optional client copy: the submitter receives a confirmation rendered by
  django-email in their own language.
- Bookings (optional `[bookings]` extra): calendar-backed booking slots with
  Google Calendar and database-backed `local` providers, per-channel row
  locking against double booking, and booker/admin confirmation emails.
- Leads: attribution capture (gclid, UTM, landing page), status FSM, and
  admin endpoints; opt-in `LeadCreationRule` decides which submissions spawn
  a Lead.
- Google Ads offline conversions (optional `[google-ads]` extra): queued
  uploads on lead status changes via the google-ads-sdk.
- Multilang emails: booker confirmations in the booker's language, admin
  notifications in the channel default; language resolution delegated to
  `django_email.language.resolve_email_language`.
- Public endpoints rate-limited; service-level throttle overrides work via
  `fallback_rate`.
- v2 Admin + Public API with Pydantic schemas and OpenAPI docs.
- Migrations squashed into a single initial migration for the Entirius epoch.
