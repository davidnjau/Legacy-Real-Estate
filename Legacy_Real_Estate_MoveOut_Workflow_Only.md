# Legacy Real Estate Agency

## Standard Operating Procedure: End-to-End Move-Out & Settlement Flow

## 1. Move-out notice

A tenant can submit a notice from the Tenant Portal for an active tenancy. If a tenant gives notice outside the portal, authorized property-management staff can record it on the tenant's behalf. The staff workflow records the notice; it does not require or store a copy of a physical letter.

The tenant selects the tenancy when they have more than one active tenancy, supplies a proposed move-out date, and may enter a reason. The date must respect the tenancy's notice period, start date, and any existing end date. There can be only one submitted or accepted notice per tenancy at a time.

Submitting a notice records it as `submitted`, sets the tenancy's proposed end date, and moves the unit from `Occupied` to `Notice Given`. The tenancy remains active. A staff member with access to the property can accept or reject the notice; rejection restores the prior tenancy end date and returns a `Notice Given` unit to `Occupied`. A tenant can withdraw a submitted notice. Staff can withdraw an accepted notice only before an inspection has started and before a settlement exists.

Accepting a notice requires selecting an active caretaker assigned to the property and branch. The caretaker cannot be the tenant. Acceptance records the review, retains the `Notice Given` unit status, and schedules a move-out inspection for the proposed date. The tenant, relevant staff, and assigned caretaker receive queued SMS notifications at applicable workflow steps.

## 2. Exit inspection

The assigned caretaker completes the inspection through the staff inspection workflow, including the caretaker WhatsApp checklist. The inspection must have an accepted notice, a completed checklist, and an actual move-out date on or after the proposed date and not in the future. A tenant cannot complete or submit their own inspection.

The caretaker records condition findings, itemized damage descriptions and amounts, whether maintenance is required, photos, and final readings for every metered utility configured for the unit. Each final meter reading must have a prior reading and cannot be lower than that reading. The exit photos are available to the tenant from the settlement tracker when present; the workflow does not automatically compare them with move-in photos.

## 3. Settlement preparation

Authorized property-management staff prepare the settlement against the accepted notice and completed exit inspection. The actual move-out date must match the inspection date when one has been recorded. The settlement uses:

- The deposit account balance for the tenancy.
- Rent and other standard-invoice arrears as of the actual move-out date, including applicable arrears calculations and approved waivers.
- Final metered utility usage, calculated from the difference between the final and previous readings using the configured rate and minimum charge.
- Itemized damage amounts recorded for the exit inspection.

The calculation is:

```text
total deductions = arrears + final utilities + damages
deduction from deposit = min(deposit balance, total deductions)
refund due = deposit balance - deduction from deposit
shortfall due = total deductions - deduction from deposit
```

Final readings, damage items, amounts, maintenance status, and an invoice-balance snapshot are saved with the settlement. Settlement preparation does not create a separate move-out utility invoice in this workflow.

The settlement enters `awaiting_approval`. The tenancy's end date is set to the actual move-out date, but its status remains `active`; the unit moves to `Deposit Pending`. The tenant and scoped staff are notified. A rejected or recalculation-required settlement can be recalculated and resubmitted.

## 4. Settlement review

Only a Branch Manager or Super Admin with access to the property can approve or reject a settlement. A review note is required for either decision. The preparer cannot review their own settlement, and staff cannot approve matters affecting their own tenancy.

Before approval, the system checks whether the invoice balances changed after preparation. If they did, the settlement is marked `recalculation_required` and must be recalculated and reviewed again. Approval records the reviewer and time and stores a hash of the approved settlement data.

An approved settlement with a refund due creates a move-out refund invoice and an open deposit-refund payable. An approved settlement with a shortfall creates a tenant exit receivable. Approval does not itself pay the refund.

## 5. Payout recording and closure

An Accountant whose session satisfies the finance-MFA requirement, or a superuser, can record a payout only after approval. The Accountant enters the payout date and reference after the external payment has been made. The application records the payout; it does not initiate an M-Pesa B2C or bank transfer.

Before recording, the system checks that the approved settlement hash, invoice balances, and deposit balance have not changed. It posts the move-out accounting entry, applies approved deposit deductions and any refund to the deposit ledger, and marks the refund invoice and settlement paid where applicable.

On successful payout recording, the tenancy status becomes `ended`. The unit moves from `Deposit Pending` to `Maintenance` if maintenance was required, otherwise to `Vacant`. The tenant receives a queued SMS with a link to the downloadable PDF settlement statement. A queued notification or recorded reference is not proof that an external payment provider performed a transfer.

## 6. Read-only tenant settlement tracker and access closure

Once a settlement exists and the tenant has no other active tenancy, the dashboard switches to a dedicated, read-only settlement tracker. It shows progress for notice, exit inspection, ledger reconciliation, management approval, and payout recording; it also displays the deposit balance, arrears, utilities, damages, deductions, refund, remaining shortfall, final readings, damage items, inspection photos when available, payout reference, and any rejection note. The tenant can download the PDF statement.

For a shortfall, the tracker directs the tenant to pay the property's Paybill using the unit as the account reference, or contact the Property Officer. The remaining balance updates when an Accountant records each collection. It does not provide an STK Push button for exit-debt clearance.

The tenant role remains available while a refund payout or exit shortfall is outstanding. It ends when the Accountant records the external refund payout, any exit shortfall has been fully recorded as collected, all move-out settlements are paid, and the tenant has no active tenancy. This closure removes tenant-portal access without disabling the user's account or removing other roles. The authenticated tenant can still use the SMS link to download their settlement statement; this is a read-only document endpoint, not dashboard access. A later tenant onboarding can restore the tenant role. If the tenant has another active tenancy, normal portal access remains available for it.

The payout is recorded manually after the external payment is made; the application does not verify that a bank or M-Pesa provider completed the transfer. Accordingly, the recorded payout reference is the application's closure event, not independent proof of receipt.

## 7. Record status and audit boundaries

The move-out process changes the tenancy status to `ended`; it does not set a global tenant status such as “Past Tenant.” Notice, inspection, settlement, approval, payout, and related accounting actions are recorded and audited by the application.

Completed move-out inspection photos are purged automatically after seven calendar years from the inspection's completion timestamp. The daily retention task holds photos until the linked tenancy has ended, the settlement is recorded as paid, any refund payable is paid, and any exit shortfall is fully collected. Photos with missing or unexpected storage keys are retained and logged for review.

This policy applies to move-out inspection photos only. It does not delete tenant KYC/profile documents, settlement calculations, posted financial journals, or audit events. The retention schedule is implemented in the application and is not, by itself, a legal-compliance guarantee.
