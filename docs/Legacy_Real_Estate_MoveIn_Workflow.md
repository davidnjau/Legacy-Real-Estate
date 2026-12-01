# Legacy Real Estate Agency

## Standard Operating Procedure: End-to-End Move-In & Tenant Onboarding Workflow

## 1. Scope and roles

The Property Officer manages move-in quotations, payment recording, tenant onboarding, and assignment of an active caretaker. The system records the tenancy, accounting entries, documents, and handover workflow. Payments recorded during manual onboarding are confirmed by the officer; the application does not independently verify an external bank or M-Pesa transfer.

The system supports both preliminary move-in reservations and full tenant onboarding:

- A reservation can exist before a tenant account or active tenancy is created. Its settlement may be `payment_pending`, `partial`, or `booked`, with an outstanding balance. A reservation can change the unit to `Booked` when the required deposit has been recorded.
- The tenant-onboarding form requires confirmation that the full quoted move-in total has been paid. It does not activate a tenant account or tenancy with an unpaid balance.

## 2. Quotation and payment clearance

The Property Officer selects an eligible vacant unit and an expected move-in date. The move-in quotation is calculated from the applicable rent and property/unit configuration. It includes:

- First-month rent, prorated from the expected move-in date.
- The applicable security deposit.
- Configured utility deposits.
- Applicable garbage, fixed-utility, and recurring property charges.

Before onboarding, the submitted quote must match the current calculated quote, including its fingerprint, and the recorded payment amount must equal the full total. If the quote changes, the officer must refresh it and confirm the payment against the updated amount.

For manual onboarding, the officer records the payment channel (`M-Pesa`, `bank transfer`, or `cash`), a transaction or office-receipt reference, and the payment date. A reference is required, and the payment date cannot be in the future. This is an officer-confirmed payment record, not an automatic reconciliation of the external transaction.

The separate reservation workflow can record payments over time. The settlement tracks amounts paid and outstanding and updates its status as payments are recorded. Reaching the configured deposit threshold can book the unit; it does not by itself create the tenant's active tenancy or portal account.

## 3. Tenant onboarding and account setup

The Property Officer submits the tenant details, unit, expected move-in date, tenancy terms, payment details, and assigned caretaker. The assigned caretaker must be active, assigned to the property, and have a phone number for the handover SMS.

Onboarding captures the tenant's required name, email, phone number, identity number, and identity document. Company tenants also require a company registration number and contact person. Occupation, employer, and next-of-kin details can be recorded where provided.

The onboarding request creates or links the tenant record, confirms the move-in payment, creates the deposit and move-in accounting records, and creates the tenancy as `active`. The tenant portal user is active immediately; a newly created account has no usable password and signs in using the phone OTP flow. The welcome SMS contains a link to the phone-OTP login page. The move-in workflow does not send an activation email or ask the tenant to set a password.

The unit becomes `Occupied` when the expected move-in date is today or earlier. For a future move-in date, the unit remains `Booked` until the move-in date.

The system creates a move-in invoice and payment receipt for the confirmed amount, and generates a tenancy agreement PDF and payment receipt PDF. It stores those documents and the tenant identity document as private tenant documents under `tenant-documents/{tenant_id}/move-in/`. They are accessed through authenticated application endpoints, not through WhatsApp presigned download links.

The onboarding response reports whether the tenant and caretaker SMS messages were queued. An account or tenancy being created does not by itself mean that a message was successfully delivered. If an existing eligible account is linked, the system queues an account-link/tenancy notification rather than treating it as a new-account activation.

## 4. Tenant portal and WhatsApp access

The tenant signs in to the web portal using the registered phone number and the phone OTP sign-in flow. The account is not activated by opening a one-time email link or setting a password during move-in onboarding.

WhatsApp access is not pushed automatically after onboarding. To link WhatsApp, the tenant sends their registered phone number to the bot and verifies a six-digit code sent to that phone. After verification, the bot opens its tenant menu, which supports:

- Rent balance.
- Tenant-initiated rent payment.
- Recent payment receipts.
- Reporting an issue or maintenance request.

The bot does not automatically send the move-in receipt or lease PDF, and it does not provide the documented “My Lease & Rules” menu item.

## 5. Caretaker move-in handover

Onboarding creates a move-in handover package for the assigned caretaker. The caretaker receives an assignment SMS and can access the checklist in the Caretaker Portal. A verified caretaker can also access caretaker services and checklists through the WhatsApp bot.

The caretaker may submit the inspection on or after the tenancy start date. The handover requires:

1. **Keys and configured inventory:** The caretaker records the number of keys issued. If the property has configured default handover items, the caretaker must record an issued quantity for every configured item. With no configured items, the inventory-item prompts are empty, but the separate keys-issued field and general key-handover checklist remain.
2. **Condition checklist:** The caretaker records the condition of every required area in each room. Areas marked as needing attention require notes.
3. **Meter readings:** The caretaker records one opening reading for each configured, metered water or electricity utility effective on the move-in date. A meter identifier must be configured for each such utility.
4. **Photos:** At least one handover photo is required, with a maximum of ten. Photos are classified as condition or water-meter evidence; they are not attached to individual room/area checklist entries. If water is metered, a clear water-meter photo is also required. An electricity-meter photo is not specifically required.

Handover photos are stored privately under `move-in/{package_id}/`.

After submission, the package status is `submitted` and the relevant property staff receive an SMS notification. A Property Officer must review and confirm the submission; only then does the status become `confirmed`. Confirmation records the opening readings in the unit's meter data and, for water, in the tenancy's base water-meter reading. The tenant and caretaker receive confirmation SMS messages.

## 6. Monthly billing after move-in

The scheduled billing task runs every 60 seconds. For properties without metered water, it creates next-period invoice drafts after 9:00 a.m. on the 30th of the month; for February, the draft day is the day before month-end.

For properties with metered water, the caretaker reading window opens after 9:00 a.m. on the corresponding reading date (the 30th, or the February day before month-end). Caretakers receive a portal notification and SMS. Drafts are created after readings are published, with scheduled retries. Water readings are stored by billing period, so prior-period readings remain as records rather than being cleared from a single reusable field.

After readings are published, the system creates the applicable drafts. Draft invoices are then checked and issued individually on scheduler runs when their required readings are available. An invoice may remain held if its reading is missing; publication does not wait for all metered units in a building to be verified.

Issued invoices are available in tenant billing and tenants receive an SMS notice. Rent payment, including M-Pesa STK Push where available, is initiated by the tenant through the portal or the WhatsApp bot's Pay rent flow. The invoice notice does not automatically push an STK request through WhatsApp.

## 7. Implemented workflow states and boundaries

- Move-in settlements can be pending payment, partial, booked, paid, move-in pending, active, or cancelled. A pending or partial settlement is a reservation record, not an active tenant account.
- The tenancy is created as `active` during onboarding, including when its start date is in the future; the unit is `Booked` until that date.
- A move-in handover progresses from `pending` to `submitted` to `confirmed`; caretaker submission alone does not confirm the handover.
- The Property Officer onboarding and handover review use authenticated Django endpoints. The WhatsApp bot has its own verified-contact menus and handlers; the implementation does not use shared services named `commit_tenant_onboarding` or `complete_move_in_handover`.
