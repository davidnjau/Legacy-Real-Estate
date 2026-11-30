# Legacy Real Estate Agency Platform
## Branch Manager & Accountant Portals: Sections, Workflows & Cross-Portal Integration

* **Scope:** Complete functional and workflow blueprint for the **Branch Manager Portal** (`/branch-manager/*` — 4 sections) and **Accountant Portal** (`/accountant/*` — 5 sections), mapped to the **Three-Pot Double-Entry Ledger**, **Move-In / Monthly / Move-Out Sub-Ledgers**, and all peer portals (**Director**, **Property Officer/Agent**, **Caretaker**, **Tenant**, **Landlord**, and **WhatsApp Bot**).
* **Branches & Timezone:** Nairobi & Nakuru (`Africa/Nairobi` / EAT)
* **Accounting Source of Truth:** Double-entry General Ledger (`JournalEntry` / `JournalLine`) reconciled to physical bank/M-Pesa accounts (`1010`–`1050`), driving operational sub-ledgers (`MoveInLedger`, `MonthlyLedger`, `MoveOutLedger`).

---

## 1. Shared Governance, Security & Ledger Guardrails

Both portals sit directly on top of the agency's **Maker–Checker** financial engine and **Unified Multi-Role Identity** model:

### Account Onboarding Ownership
* The **Director** invites all agency staff: **Branch Managers, Accountants, Property Officers/Agents, and Land Sales Agents**. Staff receive an email activation link and one-time code to activate their account and set a password.
* The **Property Officer/Agent** onboards **landlords, caretakers, and tenants** within their assigned branch scope. Agents do not create or assign agency staff roles.
* **Tenant and landlord accounts are active when agent onboarding is complete.** Their first and subsequent portal sign-ins use their registered phone number and an SMS one-time code; they do not complete an activation flow or create a password. Tenants may additionally link WhatsApp by sending their registered phone number to the bot and entering the SMS code. Landlords use the portal only.
* **Caretakers** receive an email activation link and one-time code to activate their account and set a password. Their separate WhatsApp linking flow verifies the registered phone by SMS OTP; it does not activate the portal account.
* Branch Managers and Accountants enroll an authenticator app (Google Authenticator-compatible TOTP) and verify it after password sign-in.

1. **Authentication & Session Security:**
   * **Login:** Email + Password + **mandatory authenticator-app TOTP** (Google Authenticator-compatible) for both **Branch Manager** and **Accountant**.
   * **Session Policy:** Single-workday session (**8–12 hours**), **"Remember this device" disabled**, and **30-minute idle inactivity timeout** (strictest-role rule applies if the staff member also holds a `TENANT` or `LANDLORD` role).
2. **Strict Maker–Checker Separation (`approver_id != preparer_id`):**
   * The **Accountant** (and **Property Officer**) acts as **Maker**—preparing remittance runs, logging expenses, matching payments, requesting waivers, and drafting move-out settlements.
   * The **Branch Manager** acts as **Checker**—reviewing evidence and approving or rejecting batches before any money leaves **Pot 2 (Landlord Trust)** or **Pot 3 (Custodial Deposits)**.
   * Every approval or rejection writes an immutable record to `AuditLog` with actor ID, role, timestamp, before/after state, and mandatory reason.
3. **Multi-Role Conflict-of-Interest Lock:**
   * If a Branch Manager, Accountant, or Agent also rents a unit or owns property managed by the firm (`User` holding multiple `UserRole` records), backend permission middleware enforces `request.user.id != target_tenancy.tenant.user_id` and `request.user.id != target_property.landlord.user_id`—blocking self-approvals on waivers, remittances, rate changes, and move-out deposit refunds.
4. **Three-Pot Solvency Protection:**
   * **Pot 1 (`1020 Agency Operating Bank`):** Earned commissions, letting fees, and agency penalties; funds staff payroll and agency `16%` Output VAT.
   * **Pot 2 (`1030 Landlord Client Trust Bank`):** Collected rent (`MonthlyLedger` + `MoveInLedger` base rent) and utility recoveries; funds approved building expenses, `7.5%` KRA MRI tax (where withheld), and net landlord payouts on the 10th.
   * **Pot 3 (`1040 Custodial Deposit Trust Bank`):** Refundable tenant security and utility deposits; never touched during monthly remittance runs and released solely upon Gate 3 Branch Manager approval of a `MoveOutSettlement`.

---

## 2. Branch Manager Portal (`/branch-manager/*` — 4 Sections)

The Branch Manager oversees daily branch operations (Nairobi or Nakuru) and serves as the primary **Checker** for financial and tenancy exceptions.

### 2.1 Section 1: Branch Dashboard (`/branch-manager/dashboard`)
* **Purpose:** Real-time branch command center scoped strictly to `branch_id` (`Nairobi` or `Nakuru`).
* **Key UI Blocks:**
  * **Branch KPI Cards:** Portfolio Occupancy %, Expected vs. Collected Rent (current month), Total Active Arrears (with `30+ days` overdue alert), Vacant & Booked Unit counts, and **Daily Cash Collected by User** (auditing on-site cash handovers in Account `1050`).
  * **Pending Approvals Counter Banner:** Direct shortcut badges showing counts of awaiting Remittance Runs, Move-Out Deposit Settlements, Waivers/Credit Notes, and Agreement Rate Edits.
  * **Cutoff Countdown Widget:** Tracks key operational dates—**9th at `23:59:59 EAT`** (Remittance Period Lock), **10th** (Landlord Payouts), and **30th** (or **Feb 28** in leap years / **Feb 27** in standard years) billing & water meter cutoff.

### 2.2 Section 2: Approval Center — Maker-Checker Queue (`/branch-manager/approvals`)
* **Purpose:** Unified approval hub eliminating scattered approval screens across the application.
* **Five Categorized Approval Tabs:**
  1. **Landlord Remittance Runs:** Reviews the Accountant-submitted 10th monthly remittance batch property-by-property (`Gross Rent Collected`, `Commission`, `16% VAT`, `7.5% MRI`, `Calendar-Month Expenses`, `Carry-Forward Deficits`, and `Net Payout`). Approving unlocks M-Pesa B2C / Bulk Bank EFT execution.
  2. **Move-Out Deposit Refunds (Gate 3 Payable Trigger):** Reviews Officer-verified `MoveOutSettlement` drafts alongside Caretaker exit room photos, conditional handover item return counts, and final water meter photos. Clicking **Approve** posts the balanced `JournalEntry` closing **Pot 3** deposit liability, transferring deductions (`Pot 3 -> Pot 2`), and creating `DepositRefundPayable` (or `TenantExitReceivable` shortfall) on the **Move-Out Ledger**.
  3. **Waivers & Credit Notes:** Approves or rejects late payment penalty waivers, pre-30th scheduled rent discounts, and post-1st credit notes initiated by Property Officers or the Accountant.
  4. **Agreement Terms & Rent Reviews:** Approves edits to `ManagementAgreement` / `PropertyAgreementOverride` rates (creating immutable `AgreementTermVersion` rows effective from the **1st of the next calendar month**) as well as bulk unit rent reviews.
  5. **Tenant Blacklist & Eviction Flags:** Reviews a Property Officer's documented default/damage history request before a former tenant is flagged in `Tenant.is_blacklisted`. Tenants with an active tenancy cannot be blacklisted; the decision and reason are audited.

### 2.3 Section 3: Operations & Arrears Control (`/branch-manager/operations`)
* **Purpose:** Supervisory oversight over Property Officers, Caretakers, vacancies, maintenance, and overdue tenants.
* **Key UI Blocks:**
  * **Arrears Escalation & Legal Action Table:** Lists tenants past the grace period (`5th`), allowing the Branch Manager to authorize formal **Demand Letters**, approve payment plans, or tag accounts for **Auctioneer / Distress Escalation**.
  * **Vacancy & Turnaround Monitor:** Displays `Vacant`, `Booked` (move-in paid awaiting move-in date), and `Notice Given` units, flagging buildings with prolonged vacancy days.
  * **Maintenance & Caretaker SLA Tracker:** Monitors open repair tickets, landlord quote approval bottlenecks, and Caretaker completion of move-in/move-out checklists and month-end water meter submissions.

### 2.4 Section 4: Branch Reports (`/branch-manager/reports`)
* **Purpose:** Branch-scoped operational and supervisory exports (PDF & Excel/CSV).
* **Standard Reports:**
  * **Daily Cash Collected by User** (reconciling physical branch cash receipts against bank deposits)
  * **Branch Collections vs. Expected Rent** (by property and Property Officer)
  * **Vacancy & Days-Vacant Analysis**
  * **Officer Lead-to-Lease Conversion & Move-In / Move-Out Summary**
* **Current data-model boundary:** The Manager report aggregates recorded cash `Payment` rows by collector, but it does not claim bank-deposit reconciliation. `BankReconciliation` is account/agency-level and has no branch-attributed deposit-slip link to those receipts. Property collection attribution is likewise limited to each payment's `collected_by` field; unattributed digital collections remain unassigned rather than being inferred to a Property Officer.

---

## 3. Accountant Portal (`/accountant/*` — 5 Sections)

The Accountant manages daily cash reconciliation, inter-pot bank sweeps, property expenses, monthly landlord remittances, move-out refund disbursements, and KRA tax schedules across Nairobi and Nakuru.

### 3.1 Section 1: Collections & Reconciliation (`/accountant/reconciliation`)
* **Purpose:** Ensures every shilling collected via M-Pesa, bank transfer, or cash is matched to the right tenant/ledger and reconciled to physical bank accounts.
* **Four Operational Tabs:**
  1. **Three-Ledger Transaction Explorer:** Filterable view across:
     * **Move-In Ledger** (indexed by `move_in_month`, showing the 3-way split—`Base Rent + Fixed Utilities`, `Security Deposit`, `Utility Deposit`—the 4-tier partial payment waterfall if applicable, and downloadable **Move-In Receipt PDFs**).
     * **Monthly Ledger** (indexed by billing month `1st`, showing cash collected by `collected_at` timestamp).
     * **Move-Out Ledger** (indexed by `move_out_month`, tracking `Pending Manager Approval`, `Approved - Awaiting Payout`, `Refund Disbursed`, and `Shortfall - Balance Owed`).
  2. **Unmatched M-Pesa Queue:** Lists Safaricom Daraja C2B payments with mistyped `unit_code` references, suggests likely tenancies by normalized `254` phone number, and allows one-click allocation with audit logging.
  3. **Bank Statement Import & Inter-Pot Sweeps:** Imports bank statements (CSV/MT940) to auto-match EFT rent deposits and records explicit `InterPotTransfer` journal entries when sweeping funds from `1010 M-Pesa Clearing` into `1020 Agency Operating Bank`, `1030 Landlord Client Trust Bank`, or `1040 Custodial Deposit Trust Bank`.
  4. **Manual Cash & Cheque Close:** Logs authorized cash/cheque receipts into Account `1050` and runs the daily end-of-day cash close check.

### 3.2 Section 2: Landlord Remittances (`/accountant/remittances`)
* **Purpose:** Reviews, submits, and executes the automated **10th-of-the-month** landlord payout batch.
* **Workflow & UI Components:**
  * **Pre-Cutoff Readiness Gate (`1st – 9th at 23:59:59 EAT`):** Displays unresolved M-Pesa items and unposted calendar-month expenses before `PeriodLock` activates at `23:59:59` on the 9th.
  * **Auto-Generated 10th Batch Table (`00:05 EAT` Celery Job):** Displays property-by-property calculations resolved via `PropertyAgreementOverride` $\rightarrow$ `Landlord.ManagementAgreement` $\rightarrow$ `TaxPolicyConfig`:
    * `Gross Rent Collected` (cash collected on Base Rent—plus Fixed Utilities only if enabled on the agreement)
    * `Less Management Commission` (`Percentage`, `Fixed`, or `Mixed`)
    * `Less 16% Output VAT on Commission` (if agency `vat_registered = True`)
    * `Less 7.5% KRA MRI Tax` (if residential & `mri_mode = AGENCY_WITHHOLDS`)
    * `Less Approved Calendar-Month Expenses & Prior-Month Carry-Forward Deficits`
    * `Net Landlord Payout` (floored at $\text{KES } 0.00$, automatically logging any unrecovered expense shortfall to `LandlordCarryForwardDeficit`)
  * **Maker Submission & Post-Approval Execution:** Accountant clicks **Submit Batch for Approval** (routing to `/branch-manager/approvals`). Once approved, Accountant triggers **Execute M-Pesa B2C Payouts** and downloads the **Bulk Bank EFT CSV**, automatically generating itemized **Landlord Statement PDFs** in MinIO (`legacy-private/statements/`).

### 3.3 Section 3: Expenses, Payroll & Deposit Trust (`/accountant/expenses-deposits`)
* **Purpose:** Manages property expense deductions (Pot 2), agency staff payroll (Pot 1), and custodial deposit payouts (Pot 3).
* **Three Sub-Tabs:**
  1. **Property Expenses (`Pot 2` Deductions):** Logs recurring building costs (caretaker wages billed to property, guards, garbage, common utilities) and landlord-approved Fundi repair invoices tagged to `expense_period` (calendar month) with receipt PDFs stored in MinIO.
  2. **Agency Staff Payroll (`Pot 1` Operating Outflow):** Calculates monthly salaries for internal staff (Agents, Accountants, Branch Managers, agency-paid Caretakers) and agent letting commission splits, deducting statutory **PAYE, NSSF, SHIF, and Affordable Housing Levy** funded strictly from Pot 1.
  3. **Pot 3 Deposit Refunds & Shortfalls (`Gate 4`):** Displays Manager-approved `DepositRefundPayable` items from the **Move-Out Ledger**, executes M-Pesa B2C / Bank EFT refunds from Account `1040`, flips settlement status to `Refund Disbursed`, and monitors open `TenantExitReceivable` shortfalls.

### 3.4 Section 4: KRA Tax & Accounting Exports (`/accountant/tax-exports`)
* **Purpose:** Generates compliant KRA tax schedules and external accounting exports using versioned `TaxPolicyConfig` parameters.
* **Key UI Blocks:**
  * **KRA Monthly Rental Income (MRI) Schedule (`eRITS / iTax`):**
    * **Mode A (`AGENCY_WITHHOLDS`):** Lists every property where Legacy Real Estate withheld `7.5%` MRI, grouped strictly **by Landlord KRA PIN** (`Landlord Name`, `KRA PIN`, `Property`, `Gross Residential Rent Collected`, `7.5% MRI Tax Deducted`, and the **5-working-day remittance deadline** after the 10th deduction).
    * **Mode B (`LANDLORD_SELF_FILES` & `EXEMPT_COMMERCIAL`):** Separate summary schedule showing gross rent reported on statements for landlords filing their own MRI by the **20th of the following month** or commercial landlords under annual income tax.
  * **Agency 16% Output VAT Schedule (`eTIMS / iTax`):** Summarizes all management commissions, letting fees, and VAT-able commercial rent invoices with `Net Fee`, `16% Output VAT`, and eTIMS CU invoice references for filing by the **20th of the following month**.
  * **KRA Filing Proof Uploader & Accounting Export:** Uploads KRA PRN/payment slips to mark the tax period `Filed & Paid` and exports double-entry journals to **QuickBooks, Sage, or Xero CSV**.
  * **Compliance Notice:** Displays the mandatory CPA-K / tax advisor verification notice alongside configured rates.

### 3.5 Section 5: Financial Statements & Audit Reports (`/accountant/reports`)
* **Purpose:** Produces formal accounting statements and trust solvency reports for the Director, auditors, and landlords.
* **Standard Reports:**
  * **Three-Pot Trust Balance Sheet & Bank Reconciliation Statement** (proving `Cash in 1030 >= Pot 2 Open Payables` and `Cash in 1040 >= Pot 3 Deposits Held`)
  * **Portfolio Rent Roll & Arrears Ageing Report** (`Current`, `1–30 Days`, `31–60 Days`, `61–90 Days`, `90+ Days`)
  * **Tenant Deposits Held Register** (grouped by Property and Landlord)
  * **Agency Commission & Net Operating Profit Statement** (Nairobi vs. Nakuru)
  * **Implementation boundary:** Staff payroll processing remains deferred; the current Accountant workflow reports agency net operating results and does not calculate, approve, or disburse staff salaries. Bank cash-close totals use recorded cash and cheque receipts; this is a daily cash count workflow, not branch-attributed bank-deposit matching.

---

## 4. How Branch Manager & Accountant Link With All Other Portals

The two portals act as the financial and governance hub connecting field operations to executive oversight and client portals:

```
┌─────────────────────────┐       Policy Rates (MRI/VAT) & Executive Roll-Ups       ┌──────────────────────────┐
│    DIRECTOR PORTAL      │◄───────────────────────────────────────────────────────►│    ACCOUNTANT PORTAL     │
│  /director/settings     │       KRA Filing Status & Three-Pot Solvency            │  /accountant/*           │
│  /director/financials   │                                                         │  (Maker / Treasury)      │
└────────────┬────────────┘                                                         └────┬────────┬────────┬───┘
             │                                                                           │        │        │
  Rate Overrides &                                                           Maker-Checker      │        │
  High-Value Approvals                                                       Submissions          │        │
             ▼                                                                           ▼        │        │
┌─────────────────────────┐       Approval Decisions & Audit Logs       ┌────────────────────────┴─┐       │
│ BRANCH MANAGER PORTAL   │◄───────────────────────────────────────────►│  PROPERTY OFFICER / AGENT│       │
│ /branch-manager/*       │       Waivers, Rate Edits, Move-Out         │  /agent/*                │       │
│ (Checker / Supervisor)  │       Inspections & Arrears Escalations     │  (Onboarding & Leasing)  │       │
└────────────┬────────────┘                                             └─────────────┬────────────┘       │
             │                                                                        │                    │
  Meter & Checklist                                                        Handover & Exit                 │
  SLA Oversight                                                            Checklists / Meters             │
             ▼                                                                        ▼                    │
┌─────────────────────────┐                                             ┌──────────────────────────┐       │
│ CARETAKER PORTAL & BOT  │────────────────────────────────────────────►│  TENANT & LANDLORD       │◄──────┘
│ /caretaker/* + WhatsApp │       Water Readings, Room Photos,          │  PORTALS & WHATSAPP BOT  │
│                         │       Key/Card Handover Counts              │  /tenant/* & /landlord/* │
└─────────────────────────┘                                             └──────────────────────────┘
```

### 4.1 End-to-End Cross-Portal Workflow Map

| Business Lifecycle Flow | Upstream Portal Action | Accountant Portal Role (`/accountant/*`) | Branch Manager Role (`/branch-manager/*`) | Downstream Portal & Bot Impact |
| :--- | :--- | :--- | :--- | :--- |
| **1. Policy & Agreement Setup** | **Director** configures global `TaxPolicyConfig` (`7.5%` MRI, `16%` VAT) in `/director/settings`. **Agent** registers property & `ManagementAgreement` in `/agent/properties/new`. | Reads active `TaxPolicyConfig` and `AgreementTermVersion` automatically during remittance & tax runs. | Approves any post-onboarding commission/MRI edits in `/branch-manager/approvals` (effective 1st of next month). | **Landlord Portal** reflects locked commission & tax terms on monthly statements. |
| **2. Tenant Move-In & Deposit Sweep** | **Agent** commits cleared move-in payment on `/agent/onboarding` (`MoveInLedger`, unit $\rightarrow$ `Booked`). **Caretaker** logs keys/cards, room photos & initial meters (`Occupied`). | Verifies the 3-way split (`Base Rent + Fixed Utilities` $\rightarrow$ Pot 2; `Deposits` $\rightarrow$ Pot 3) in `/accountant/reconciliation` and sweeps deposits from `1010` to `1040`. | Monitors vacant-to-occupied turnaround and daily cash collections on `/branch-manager/dashboard`. | **Tenant** account is active at onboarding; a welcome SMS gives portal phone-OTP sign-in instructions. Tenant may link WhatsApp with their registered phone plus SMS OTP, then view the paid Move-In Receipt PDF. |
| **3. Month-End Billing & Waivers** | **Caretaker** submits water readings on the **30th** (or **Feb 28** leap / **Feb 27** standard). **Agent** or **Accountant** submits waiver/credit note requests. | Reviews draft bills, allocates unmatched M-Pesa receipts, and posts approved credit notes to the **Monthly Ledger**. | Approves or rejects pre-30th, draft, and post-1st **Waivers & Credit Notes** in `/branch-manager/approvals`. | **1st at `00:00`:** Finalized invoices publish to **Tenant Portal** and **WhatsApp Bot** with one-tap M-Pesa STK Push. |
| **4. 10th Landlord Remittance & Tax Run** | **9th (`23:59:59`):** `PeriodLock` freezes collections & calendar-month expenses. **10th (`00:05`):** Celery computes property-wise payouts. | **Maker:** Reviews batch in `/accountant/remittances`, submits to Manager, executes M-Pesa B2C / Bank EFT, and files **KRA MRI (eRITS)** & **VAT (iTax)**. | **Checker:** Verifies property calculations and approves batch in `/branch-manager/approvals` before disbursement. | **Landlord Portal** (`/landlord/statements`) publishes itemized PDF statement; **Director Financials** (`/director/financials`) updates live Pot 1–3 & tax status. |
| **5. 4-Gate Move-Out & Deposit Refund** | **Gate 1:** **Caretaker** logs exit inspection; **Agent** verifies physical inspection (`MoveOutSettlement` = `DRAFT`). | **Gate 2 / Gate 4:** Reviews arrears/water math (`SUBMITTED`), then disburses Manager-approved refund from `1040` (`DISBURSED`). | **Gate 3 (Payable Trigger):** Inspects exit photos & deductions in `/branch-manager/approvals` and approves (`Pot 3 -> Pot 2` + `DepositRefundPayable`). | **Tenant Portal & WhatsApp Bot** update Deposit Tracker to `Refund Disbursed` (or `Balance Owed` shortfall); unit returns to `Vacant`. |

---

## 5. Summary of Cross-Portal Data & Navigation Linkages

| Connected Portal | Data Sent TO Branch Manager & Accountant | Data Received FROM Branch Manager & Accountant |
| :--- | :--- | :--- |
| **Director Portal** (`/director/*`) | Global `TaxPolicyConfig` rates (`MRI`, `VAT`), default commission policies, staff payroll approvals, and cross-branch oversight directives. | Live Three-Pot solvency balances, Nairobi vs. Nakuru commission profit, KRA MRI/VAT filing receipts, and immutable `AuditLog` trails. |
| **Property Officer / Agent Portal** (`/agent/*`) | `MoveInLedger` entries, `ManagementAgreement` / override terms, waiver requests, landlord-approved repair tickets, and Gate 1 verified Move-Out Inspections. | Unlocked payout/settlement statuses, approved waivers, unmatched M-Pesa allocations, and arrears escalation instructions. |
| **Caretaker Portal & WhatsApp Bot** (`/caretaker/*`) | Month-end water meter readings (`30th` / `Feb 27–28`), move-in/move-out condition photos, conditional key/card handover counts, and maintenance quotes. | Monthly caretaker wage disbursements (`Pot 2` property expenses or `Pot 1` payroll) and Manager SLA escalations. |
| **Tenant Portal & WhatsApp Bot** (`/tenant/*`) | M-Pesa STK Push / Paybill collections (`unit_code`), maintenance fault reports, and move-out notices. | Official payment receipts, approved waiver credit notes, and Move-Out Deposit Settlement statuses & B2C refunds. |
| **Landlord Portal** (`/landlord/*`) | Repair quote approvals (via `/landlord/approvals`), KRA PIN / residency details, and bank / M-Pesa payout preferences. | Itemized monthly remittance PDF statements (`/landlord/statements`), M-Pesa B2C / Bank EFT payouts, and KRA MRI withholding records. |