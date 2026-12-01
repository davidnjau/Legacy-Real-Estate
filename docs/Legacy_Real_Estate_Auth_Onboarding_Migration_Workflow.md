# Legacy Real Estate Agency Platform

## Authentication, Onboarding, Multi-Role Identity, and Data Migration

This document describes the workflows implemented in the repository. It replaces assumptions in the earlier specification that are not supported by the current code.

## 1. Identity and access model

- A person has one user account and profile. Agency roles are assigned through agency memberships and role groups; a user can have more than one role.
- Staff access is scoped to an agency and selected branches. Caretakers are additionally assigned to properties.
- Tenant and landlord accounts are provisioned by the agency. Public self-registration endpoints for either role are disabled.
- Portal access is checked against the account's active roles and agency/property relationships. Linking an existing account does not create a second user.

| Account type | Provisioned by | Sign-in method | WhatsApp |
| --- | --- | --- | --- |
| Director, Branch Manager, Accountant, Property Officer / Agent, Land Sales Agent | Director | Email or phone plus password; financial roles use authenticator-app MFA | Not a supported bot role |
| Caretaker | Property Officer | Email or phone plus password after invitation activation | Supported |
| Tenant | Property Officer or property migration | Registered phone plus SMS one-time code | Supported after phone verification |
| Landlord | Property Officer | Registered phone plus SMS one-time code | Not available; the bot directs landlords to the portal |

## 2. Authentication and verification defaults

Defaults are configurable in application settings:

- SMS sign-in codes expire after **5 minutes**.
- SMS codes allow **5 attempts**; a new code is rate-limited by a **60-second resend cooldown**.
- Tenant and landlord phone-OTP sessions default to **12 hours**, not 30 days.
- Staff and caretaker accounts use passwords. Super Admin (Director), Branch Manager, Accountant, and superuser accounts are prompted for TOTP authenticator MFA. Other staff roles do not receive that finance-MFA requirement.
- Email activation codes for staff and caretakers default to **15 minutes**.

The code uses active/inactive account state and role assignments; it does not use the `PENDING_ACTIVATION` / `ACTIVE` user status fields described in the earlier document.

## 3. Staff and caretaker activation

### Staff

1. A Director creates a staff membership, selects one or more eligible staff roles, and assigns one or more branches.
2. For a new account, the system sends an email with an activation link and six-digit code.
3. The invitee follows the link, enters the code, and sets a password that passes the configured password validators. Successful activation enables the account.
4. The user signs in with email or phone and password. Financial roles complete TOTP setup or verification when prompted.
5. If the Director selects an existing active agency account, the role and branch scope can be added without resetting its password; the existing user receives a role-added SMS.

### Caretakers

1. A Property Officer invites a caretaker by email and assigns one or more properties.
2. A new caretaker receives an email with an activation link and six-digit code. The caretaker sets a password of at least 12 characters; successful activation creates the caretaker account and property assignments.
3. An existing active account can be linked directly when the selected account's email, name, phone, and identity details match. The caretaker role and property assignments are then added without creating a duplicate account.

## 4. Tenant onboarding and portal access

### New move-in

1. A Property Officer selects an available unit, enters the tenant and tenancy details, uploads the required identity document, assigns an active caretaker to the move-in inspection, and records the payment channel, transaction reference, payment date, and amount.
2. The submitted quote must match the current move-in quote, and the full move-in amount must be confirmed as paid before onboarding proceeds.
3. The system records the move-in settlement and payment, creates or links the tenant account and tenancy, and prepares the move-in package and accounting records.
4. The tenant receives a welcome SMS. The normal message directs the tenant to sign in with their registered phone and request a one-time SMS code. The assigned caretaker receives a move-in inspection notification.
5. The tenant signs in with phone and SMS code; a successful residential sign-in creates a session using the configured tenant-session lifetime.

An existing account can be linked when the Property Officer selects it and its account contact/KYC details match the tenant record. The tenant cannot be assigned to inspect their own move-in.

### Tenant account activation and repeat sign-in

- Tenant phone-OTP requests are matched to agency tenant records and active tenancies. The code is sent to the registered phone; successful verification activates or signs in to the matched account.
- The phone number recorded for the tenant must match. Identity details are checked where present; activation cannot be used to replace a registered phone number.
- Tenant registration without agency provisioning is disabled.

## 5. Landlord onboarding and portal access

1. A Property Officer creates the landlord record with its registered contact details and sends the welcome SMS.
2. The landlord signs in on the website using the registered phone and a one-time SMS code. The phone-OTP flow can activate the pending landlord account and attach the landlord role.
3. Landlord accounts do not use passwords in this residential sign-in flow. Public self-registration is disabled.
4. WhatsApp landlord access is not available; the bot directs landlords to the website.

## 6. WhatsApp verification

1. A tenant or caretaker starts a chat and replies with the phone number registered to the agency account.
2. The bot checks for a matching tenant or caretaker account and sends a six-digit SMS verification code to that registered number.
3. The person replies in WhatsApp with the code. A successful verification links the WhatsApp contact to the account and opens the available entry menu. Where applicable, tenant activation is completed as part of this verification.
4. Later messages from the verified contact can continue to the linked menu without repeating the initial phone-and-code verification.

The implemented first-contact flow asks for the **registered phone number**, not a National ID/passport number. The verification code expires after five minutes, permits five attempts, and is subject to the 60-second resend cooldown. Landlords are explicitly excluded from WhatsApp access.

## 7. Linking accounts and adding roles

- A single account can hold more than one portal role, for example staff and tenant.
- Staff and caretaker workflows support explicit selection of an existing account, with identity/contact checks and agency-scope checks before roles are added.
- Walk-in tenant onboarding can link an existing active agency account when the selected account and tenant details match.
- The migration wizard does **not** automatically attach a tenant role to any account that happens to share an email or phone. An account conflict must be resolved; the import is not a general account-linking workflow.
- Adding a role preserves the existing account credentials. Role-specific access remains subject to branch, property, and other permission checks.

## 8. Property and tenancy migration

The current Property Officer wizard is property-scoped: select a saved property, upload `units.csv`, then `tenancies.csv`, preview, resolve errors, and commit. The user interface accepts CSV files. The backend parser also supports XLSX worksheets named for supported sheets, but the property-scoped inventory import accepts only **Units** and **Tenancies**.

### Inputs

- The selected property must already exist and have saved unit-type definitions. Each imported `unit_type` must match a saved type.
- Units require `unit_code`, `unit_type`, and `occupancy_status` (`Vacant`, `Occupied`, or `Notice Given`). Optional fields include unit label, block/floor details, bedrooms, and KPLC meter number.
- For a property with a configured water utility, each unit row also requires `water_meter_no` and `water_current_reading`. That reading becomes the starting meter baseline.
- Tenancies require `unit_code`, `tenant_name`, `tenant_phone`, and `tenancy_start_date` for occupied or Notice Given units. Optional fields include tenant email and identity/KYC data, tenancy terms, expected move-out date for Notice Given units, opening arrears and its `arrears_as_of` date, and opening security/utility deposit balances.
- Enter dates as `DD/MM/YYYY` in the wizard. The parser also accepts ISO dates. Combined uploads may not exceed 10 MB.

### Preview and commit

1. **Preview** validates the files and reports rows that will be created, skipped records, and row-level errors. Preview does not persist records, provision accounts, or send messages.
2. Correct any errors and preview again. The commit is available only when validation succeeds.
3. **Commit** imports the batch atomically. Invalid data or a conflict prevents a partial import.
4. Existing unit and tenancy records are reported and skipped rather than overwritten.
5. Opening arrears are imported as migration balances. Opening deposit balances are recorded as opening ledger adjustments when supplied; they are not imported as a history of deposit receipts.
6. Historical payments and historical deposit transactions are not imported. Payments made through the platform use its normal payment flow.
7. For occupied tenants, the import provisions or reuses a correctly linked tenant account and queues a welcome SMS after a successful commit. The welcome SMS instructs the tenant to sign in using the registered phone and request a one-time code.

Notice Given units are imported with active tenancies; the expected move-out date is optional and applies only to those units. Preview may report existing records as skipped; it does not overwrite their tenancy details.

## 9. Billing after onboarding or migration

The monthly billing cycle is implemented as a scheduled task that runs every minute. It uses local dates and configured property utility requirements; it is not a single fixed "30th at night, publish at 00:00 on the 1st" transaction.

- For properties without metered water, the task prepares next-period draft invoices on the configured monthly draft day (normally the 30th; February uses the penultimate day).
- For properties with metered water, it notifies caretakers when readings open (normally the 30th; February uses the 27th in a non-leap year or 28th in a leap year). Drafting follows the published readings.
- On scheduler runs, due drafts are published only when required water-reading checks pass. Drafts that are missing required readings remain held and are retried.
- Successfully published invoices are sent to the tenant and staff notification flows.

The imported water meter reading is used as the prior-reading baseline for the next applicable reading. Whether the cycle runs on time depends on the scheduled task and its worker/broker being operational.

## 10. Important differences from the earlier DOCX

- **30-day sessions:** not the configured default; residential sessions default to 12 hours.
- **Tenant/landlord activation codes:** the normal welcome SMS templates tell the user to sign in and request a phone OTP. They do not include the separate 48-hour activation challenge code.
- **Bulk migration OTP:** the property import does not create a 72-hour OTP or send an activation OTP. It provisions the account and sends a welcome message for phone-OTP sign-in.
- **Existing staff accounts during migration:** the import does not automatically match and attach tenant roles to unrelated active staff/caretaker accounts. Resolve account conflicts rather than assuming an automatic role link.
- **WhatsApp identity prompt and roles:** current verification uses registered phone plus SMS OTP and supports tenant/caretaker access. It does not use National ID/passport as the first prompt and does not enable landlord or agent menus.
- **Fixed billing timestamps:** the scheduled billing code uses computed dates, metered-reading readiness, and due-draft checks; it does not guarantee publication exactly at 00:00 on the first day.

There are separate 48-hour tenant and landlord activation-challenge records/endpoints in the code. Because the normal onboarding SMS does not deliver those challenge codes, the supported user-facing instructions above follow the welcome SMS and phone-OTP login behavior rather than describing those records as delivered activation OTPs.

## Implementation references

- Authentication, staff and residential onboarding: [`apps/core/users/views.py`](apps/core/users/views.py)
- Role and finance-MFA policy: [`apps/core/users/roles.py`](apps/core/users/roles.py)
- Login backend and OTP/session settings: [`apps/core/users/authentication.py`](apps/core/users/authentication.py), [`apps/core/config/settings.py`](apps/core/config/settings.py)
- Property migration logic: [`apps/core/users/legacy_imports.py`](apps/core/users/legacy_imports.py)
- Migration wizard: [`apps/website/components/property-officer/LegacyImportManager.tsx`](apps/website/components/property-officer/LegacyImportManager.tsx)
- WhatsApp verification: [`apps/core/users/whatsapp_bot.py`](apps/core/users/whatsapp_bot.py)
- SMS templates: [`apps/core/users/sms.py`](apps/core/users/sms.py)
- Scheduled billing and meter-reading dates: [`apps/core/users/tasks.py`](apps/core/users/tasks.py), [`apps/core/users/water_readings.py`](apps/core/users/water_readings.py)
