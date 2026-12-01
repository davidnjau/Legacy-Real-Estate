# Legacy Real Estate Agency Platform
## Accountant Portal: Manual KRA Tax Filing Workflow & System Requirements

* **Scope:** Manual monthly filing workflows bridging Legacy Real Estate's **Three-Pot Double-Entry Ledger** with **KRA eTIMS Lite**, **iTax**, and **eRITS**—covering **Agency 16% Output VAT** (Pot 1) and **Landlord 7.5% Monthly Rental Income (MRI) Tax** (Pot 2).
* **Primary Portal Route:** `/accountant/tax-exports` (linked to `/accountant/remittances`, `/director/settings`, `/director/financials`, and `/landlord/statements`)
* **Primary Actor:** **Accountant** (Tax Preparer, Filer & Payer), using tax parameters configured by the **Director** in `/director/settings`.

---

## 1. How the System Connects to Manual KRA Filing

Without automated KRA API (OSCU) hooks, the Accountant Portal acts as the **calculation, grouping, and audit-archiving engine**, while KRA's web portals (**eTIMS Lite**, **iTax**, and **eRITS**) serve as the external declaration and payment channels:

```
┌──────────────────────────────────┐
│  1. DIRECTOR POLICY SETTINGS     │  Sets configurable tax parameters (7.5% MRI,
│     /director/settings           │  16% VAT, VAT mode, filing day offsets)
└────────────────┬─────────────────┘
                 ▼
┌──────────────────────────────────┐
│  2. 10th REMITTANCE RUN          │  Separates MRI-eligible Base Rent from
│     /accountant/remittances      │  water/deposits; computes VAT & MRI per property
│     (Approved by Branch Manager) │  and posts liabilities to Accounts 2310 & 2320
└────────────────┬─────────────────┘
                 ▼
┌──────────────────────────────────┐
│  3. ACCOUNTANT TAX EXPORTS       │  Generates formatted Excel/CSV schedules
│     /accountant/tax-exports      │  grouped by Landlord KRA PIN + stores receipts
└───────┬──────────────────┬───────┘
        │                  │
        ▼                  ▼
┌───────────────────┐  ┌───────────────────────────┐
│  KRA eTIMS Lite   │  │  KRA eRITS / iTax Portal  │
│  & iTax (VAT)     │  │  (7.5% MRI Withholding)   │
│  Pot 1 -> Due 20th│  │  Pot 2 -> Due 5 Work Days │
└───────┬───────────┘  └───────────┬───────────────┘
        │                          │
        └────────────┬─────────────┘
                     ▼
┌──────────────────────────────────┐
│  4. PROOF UPLOAD & AUDIT CLOSE   │  Accountant uploads iTax acknowledgments &
│     /accountant/tax-exports      │  PRN slips -> /director/financials = Filed & Paid
└──────────────────────────────────┘
```

### Core Tax & Ledger Rules Governing the Exports
1. **Cash-Collected Basis Only:** Both Agency Output VAT and Landlord MRI tax are computed strictly on **actual cash collected** during the closed calendar month (locked on the **9th at `23:59:59 EAT`**)—never on unpaid tenant arrears.
2. **Line-Item Isolation:**
   * **Pot 2 (Landlord Trust — Account `2310 KRA MRI Tax Payable`):** Calculated at `7.5%` on collected **Base Rent** for resident residential landlords within the configured annual threshold (`KES 288,000 – KES 15,000,000`), excluding metered water, pass-through fixed utilities (unless bundled/configured), commercial rent, and Pot 3 security/utility deposits.
   * **Pot 1 (Agency Operating — Account `2320 Output VAT Payable`):** Calculated at `16%` on earned **Management Commissions**, **Letting/Placement Fees**, and any VAT-able agency charges (when `agency_vat_registered = True`).
3. **Per-Landlord KRA PIN Grouping:** MRI tax is never exported as a single anonymous lump sum. Every schedule rows out deductions **by individual Landlord KRA PIN and Property** so KRA credits each landlord's tax ledger accurately.

---

## 2. Step-by-Step Manual Filing Workflows

### 2.1 Filing the Agency's 16% Output VAT Manually (`Pot 1` $\rightarrow$ KRA)
* **Deadline:** On or before the **20th day of the following month** (e.g., November commissions/fees filed and paid by **December 20**).
* **Cash Source:** **Pot 1 (`1020 Agency Operating Bank Account`)**.

| Step | Where It Happens | Exact Accountant Action |
| :--- | :--- | :--- |
| **1. Export VAT Schedule** | `/accountant/tax-exports` | After the Branch Manager approves the 10th remittance batch, download the **Monthly Agency Output VAT Schedule (Excel/CSV)** listing each landlord's `KRA PIN`, `Management Commission`, `Letting Fees`, `Net Taxable Amount`, and `16% Output VAT`. |
| **2. Issue Invoices on eTIMS Lite** | **KRA eTIMS Lite** (`ecitizen.kra.go.ke` / eTIMS App) | Log in under Legacy Real Estate's PIN and raise an electronic tax invoice for each landlord's commission and letting fee using the **landlord's KRA PIN** and `16%` VAT rate so KRA records the sale in real time. Issue matching eTIMS Credit Notes for any post-billing fee reversals. |
| **3. Verify Supplier Input VAT** | Agency Expense Records + **iTax** | Gather supplier eTIMS invoices for VAT-able agency overhead (internet, software, office supplies) and confirm **Legacy Real Estate's KRA PIN** appears on each invoice before claiming input VAT. |
| **4. Submit VAT Return** | **KRA iTax** (`itax.kra.go.ke`) | Open **Returns $\rightarrow$ File Return $\rightarrow$ Value Added Tax (VAT)**, verify Output VAT (Sales) against your eTIMS commission invoices and Input VAT (Purchases) against valid supplier eTIMS invoices, validate, and click **Submit** (or submit a **NIL return** if zero taxable fees were earned). |
| **5. Generate PRN & Pay** | **KRA iTax** + Bank / Paybill `222222` | Open **Payments $\rightarrow$ Payment Registration $\rightarrow$ VAT**, generate the **Payment Registration Number (PRN)**, and pay the net VAT payable from **Pot 1 (`1020`)** on or before the **20th**. |
| **6. Archive Proof in Portal** | `/accountant/tax-exports` | Upload the iTax VAT Return Acknowledgment PDF and PRN Payment Receipt; enter the PRN reference to mark the month's VAT status **`Filed & Paid`**. |

### 2.2 Filing Landlords' 7.5% MRI Tax Manually (`Pot 2` $\rightarrow$ KRA)
The manual MRI workflow follows one of two tracks depending on each landlord's `mri_mode` configured on their Management Agreement:

#### Track A: Legacy Real Estate Is a KRA-Appointed Rental Income Tax Agent (`mri_mode = AGENCY_WITHHOLDS`)
* **Deadline:** Within **5 working days** after the 10th remittance deduction (e.g., deducted on **December 10** $\rightarrow$ remitted on or before **December 17**).
* **Cash Source:** **Pot 2 (`1030 Landlord Client Trust Bank Account`)**.

| Step | Where It Happens | Exact Accountant Action |
| :--- | :--- | :--- |
| **1. Export MRI Withholding Schedule** | `/accountant/tax-exports` | Immediately after the 10th remittance run, download the **KRA MRI Tax-Agent Withholding Schedule (Excel/CSV)** filtered to `AGENCY_WITHHOLDS` properties, grouped by **Landlord KRA PIN**. |
| **2. Submit Schedule & Generate PRN** | **KRA iTax / eRITS** (`erits.kra.go.ke`) | Log in under Legacy Real Estate's PIN, open **Payments $\rightarrow$ Payment Registration** (Rental Income Tax Agent / Withholding), and enter/upload each landlord's **KRA PIN**, **Property Details**, **Gross Residential Rent Collected**, and **7.5% MRI Tax Deducted** so KRA issues per-landlord **Withholding Certificates**. |
| **3. Pay Within 5 Working Days** | Bank / eCitizen Paybill `222222` | Remit the total withheld MRI from **Pot 2 (`1030`)** within **5 working days** of the 10th deduction. |
| **4. Archive Proof & Certificates** | `/accountant/tax-exports` $\rightarrow$ `/landlord/statements` | Upload the KRA PRN payment receipt and attach each landlord's KRA Withholding Certificate so the landlord sees their tax credit when submitting their monthly MRI return on eRITS by the 20th. |

#### Track B: Landlord Self-Files MRI (`mri_mode = LANDLORD_SELF_FILES`) or Commercial Property (`EXEMPT_COMMERCIAL`)
* **Action on the 10th:** The remittance engine deducts **`KES 0.00`** for MRI and automatically prints a **Tax Filing Reference Box** on the landlord's Monthly Statement PDF (`/landlord/statements`) showing **Gross Residential Rent Collected** (or Commercial Gross Rent).
* **Action by the 20th:** The individual landlord logs into **KRA eRITS (`erits.kra.go.ke`)** or **iTax** under their own PIN and files/pays their own return on or before the **20th of the following month**.

---

## 3. What Must Be Built in the Accountant Portal to Support Manual Filing

To make manual KRA filing fast, error-free, and fully auditable without spreadsheets outside the app, the following components must be completed across **`/accountant/remittances`** and **`/accountant/tax-exports`**:

### 3.1 Prerequisite Data & Ledger Readiness (Upstream Dependencies)
1. **Validated Landlord Tax Profiles (`LandlordProfile`):**
   * Mandatory `kra_pin` field (format-validated `A000000000Z` / `P000000000Z`), `residency_status` (`RESIDENT` | `NON_RESIDENT`), `mri_mode` (`AGENCY_WITHHOLDS` | `LANDLORD_SELF_FILES` | `EXEMPT_COMMERCIAL`), and optional `erits_property_id` per building.
2. **Pre-Cutoff Reconciliation Gate (`/accountant/reconciliation`):**
   * Ensures all M-Pesa Paybill payments for the closed month are matched before the **9th at `23:59:59 EAT`** lock so Gross Rent Collected on tax schedules matches bank cash 100%.
3. **Approved 10th Remittance Run (`/accountant/remittances`):**
   * Locks the exact monthly figures into `RemittanceLine` records and credits **Account `2310 KRA MRI Tax Payable`** and **Account `2320 Agency Output VAT Payable`**.

### 3.2 Exact UI & Export Specifications for `/accountant/tax-exports`

#### Component 1: Period & Branch Control Header + Compliance Banner
* **Controls:** `Tax Period (Month/Year)` selector, `Branch` filter (`All Branches` | `Nairobi` | `Nakuru`), and active `TaxPolicyConfig` summary pill (showing active MRI `%`, VAT `%`, and VAT mode from `/director/settings`).
* **Deadline Countdown Cards:**
  * **Card A — KRA MRI Tax-Agent Remittance:** Displays total withheld (`Account 2310`), statutory deadline (`10th + 5 working days`), and status badge (`Awaiting Remittance` | `Filed & Paid` | `Overdue`).
  * **Card B — Agency 16% Output VAT:** Displays total Output VAT (`Account 2320`), statutory deadline (`20th of following month`), and status badge.
* **CPA-K Verification Notice:** Displays the standard notice confirming that configured rates and filing dates are governed by `/director/settings` and verified with the agency's tax advisor.

#### Component 2: Tab 1 — KRA MRI Withholding Schedule (eRITS / iTax Export)
* **Filter Sub-Tabs:** `Agency-Withheld MRI (To Remit)` vs. `Landlord Self-Filed / Commercial (Informational)`.
* **On-Screen Preview Table & Downloadable CSV/Excel Columns:**
  1. `Tax Period` (e.g., `2026-11`)
  2. `Landlord Full Name`
  3. `Landlord KRA PIN`
  4. `Residency Status` (`RESIDENT` / `NON_RESIDENT`)
  5. `Property Name & Branch`
  6. `KRA eRITS Property / LR Reference`
  7. `MRI Mode` (`AGENCY_WITHHOLDS` / `LANDLORD_SELF_FILES` / `EXEMPT_COMMERCIAL`)
  8. `Gross Residential Rent Collected (KES)` *(Base Rent cash collected; excludes water & deposits)*
  9. `Applicable Tax Rate (%)` (`7.5%` or `0.0%`)
  10. `MRI Tax Withheld (KES)`
  11. `Statutory Due Date` (`10th + 5 working days`)
* **Actions:** **Download eRITS MRI Excel/CSV** + **Download Per-Landlord Withholding Summary PDF**.

#### Component 3: Tab 2 — Agency 16% Output VAT Schedule (eTIMS Lite & iTax Export)
* **On-Screen Preview Table & Downloadable CSV/Excel Columns:**
  1. `Tax Period` (e.g., `2026-11`)
  2. `Client / Landlord Name`
  3. `Client / Landlord KRA PIN` *(required when raising eTIMS Lite tax invoices)*
  4. `Property Name & Branch`
  5. `Revenue Stream` (`Management Commission` | `Letting Fee` | `Commercial Rent VAT` | `Credit Note Reversal`)
  6. `VAT Calculation Mode` (`VAT_EXCLUSIVE` | `VAT_INCLUSIVE`)
  7. `Net Taxable Fee (KES)`
  8. `VAT Rate (%)` (`16.0%`)
  9. `Output VAT Amount (KES)`
  10. `Gross Billed Total (KES)`
  11. `eTIMS Lite Invoice Number` *(editable field where Accountant logs the eTIMS CU/invoice number issued)*
* **Actions:** **Download iTax / eTIMS VAT Excel/CSV** + inline **Save eTIMS Invoice Numbers** action.

#### Component 4: Tab 3 — KRA Filing Proof Uploader & Ledger Closure
* **Purpose:** Closes the accounting liability in the General Ledger once payment is made to KRA and updates executive visibility on `/director/financials`.
* **Required Form Fields per Tax Obligation (`MRI_WITHHOLDING` and `AGENCY_VAT`):**
  * `KRA Payment Registration Number (PRN)`
  * `iTax Return Acknowledgment Number`
  * `Amount Paid (KES)` & `Payment Date`
  * `Source Bank Account` (`1030 Landlord Client Trust` for MRI; `1020 Agency Operating Bank` for Agency VAT)
  * `File Uploads (MinIO legacy-private/tax-filings/):`
    * **iTax Return Acknowledgment PDF**
    * **KRA / Bank PRN Payment Slip PDF**
    * **Per-Landlord MRI Withholding Certificates** (automatically surfaced in `/landlord/statements` for each landlord)
* **Automated Ledger Effect on Save:**
  * Posts a balanced `JournalEntry` clearing **Account `2310` (MRI Payable)** against **Account `1030` (Trust Bank)**, or **Account `2320` (Output VAT Payable)** against **Account `1020` (Operating Bank)**, and flips the period's compliance badge on `/director/financials` to **`Filed & Paid`**.