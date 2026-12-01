# Legacy Real Estate Agency Platform
## Complete Financial, Remittance, Expense & Tax Workflow Specification

* **Scope:** Three-Pot Trust Accounting, Move-In / Monthly / Move-Out Ledgers, Automated 10th Remittance Engine, Maker-Checker Approvals, Landlord Payouts, Staff Payroll & KRA Tax Filing (MRI & VAT)
* **Branches Covered:** Nairobi & Nakuru
* **Implementation Priority:** Phase 1 Core Financial Engine $\rightarrow$ Phase 2 Accountant & Branch Manager Portals

---

## 1. System Architecture: The Three-Pot Trust Ledger & Operational Sub-Ledgers

To guarantee strict financial governance and prevent client rent or refundable security deposits from ever being used to fund agency operating expenses, the PostgreSQL double-entry ledger partitions every shilling into **three ring-fenced cash pots** fed by **three distinct operational sub-ledgers**.

### 1.1 The Three Ring-Fenced Cash Pots

1. **Pot 1 — Agency Income (Operating Account):**
   * Holds earned management commissions, new-tenant letting/placement fees, and agency-retained penalties.
   * Funds internal agency staff payroll (Agents, Accountants, Branch Managers), statutory payroll deductions, office overhead, and the agency's 16% Output VAT payable to KRA.
2. **Pot 2 — Landlord Trust Funds (Client Rent Clearing Account):**
   * Holds gross rent and utility recoveries collected on behalf of landlords during a calendar month.
   * Remains ring-fenced until the automated remittance run on the **10th of the following month**, when commissions, VAT on commissions, KRA MRI withholding tax, and approved calendar-month building expenses are deducted before remitting the net payout to each landlord.
3. **Pot 3 — Deposits Held in Trust (Custodial Deposit Liability):**
   * Holds refundable tenant **Security Deposits** and **Utility Deposits** swept into a dedicated Custodial Trust Bank Account.
   * Never counted as agency income and never included in monthly landlord rent payouts. Funds leave Pot 3 exclusively upon an approved **Move-Out Inspection** and **Move-Out Ledger** settlement.

### 1.2 The Three Operational Sub-Ledgers

| Sub-Ledger | Indexed By | Scope & Lifecycle Rules |
| :--- | :--- | :--- |
| **1. Move-In Ledger** | **Move-In Month** (`move_in_month`, *not* record creation date) | Records paid move-in invoices split into three explicit lines: **(a) Move-In Rent + Fixed Utilities**, **(b) Security Deposit**, and **(c) Utility Deposit**. Sets unit status to `Booked` (then `Occupied` at handover), provides a downloadable **Move-In Receipt PDF**, and remains permanently archived under the move-in month after the tenant transitions to the Monthly Ledger. |
| **2. Monthly Ledger** | **Billing Month** (`1st` of each month) | Holds recurring monthly rent, fixed utilities, metered water charges, and approved waivers. Drafted on the **30th of every month**—except **February**, which drafts on the **28th in a leap year (29 days)** and the **27th in a standard year (28 days)**. Newly moved-in tenants enter this ledger on their first month-end cutoff after move-in. |
| **3. Move-Out Ledger** | **Move-Out Month** (`move_out_month`) | Created automatically when the **Property Officer (Agent)** approves a submitted Caretaker Move-Out Inspection. Logs the net deposit refund payable (or shortfall owed) and tracks the real-time **Deposit Settlement Status** (`Pending Manager Approval`, `Approved - Awaiting Payout`, `Refund Disbursed`, or `Balance Owed by Tenant`). |

### 1.3 Financial Impact Matrix Across the Three Pots

| Financial Event | Pot 1: Agency Income | Pot 2: Landlord Trust Funds | Pot 3: Deposits Held in Trust |
| :--- | :--- | :--- | :--- |
| **Move-In Invoice Paid** *(Move-In Ledger)* | **+** Letting fee *(if charged per agreement)* | **+** Move-in month **Rent + Fixed Utilities** *(allocated to move-in month remittance)* | **+** **Security Deposit** & **Utility Deposit** *(swept to custodial account)* |
| **Monthly Rent & Utilities Collected** *(Monthly Ledger)* | **No direct entry** *(commission splits on the 10th)* | **+** Gross Rent + Metered Water + Fixed Utilities collected | **No effect** |
| **Waivers & Credit Notes** *(Pre-30th, Draft, or Post-1st)* | **-** Waived agency fees *(or reduced commission if rent waived)* | **-** Waived rent or utility receivables | **No effect** |
| **Calendar-Month Property Expenses** | **No effect** | **-** Deducted from that property's Pot 2 pool | **No effect** |
| **Management Commission** *(10th Run)* | **+** Earned commission (`5%` to `12%` of collected rent) | **-** Deducted from landlord's collected rent | **No effect** |
| **16% Output VAT on Commission** *(10th Run)* | **+** Collected into Agency VAT Payable liability for KRA | **-** Deducted from landlord's collected rent *(if agency VAT-registered)* | **No effect** |
| **7.5% KRA MRI Tax** *(10th Run)* | **No effect** *(agency never pays MRI on commissions)* | **-** Withheld per Landlord KRA PIN *(if `withhold_mri = True`)* | **No effect** |
| **Move-Out Invoice** *(Move-Out Ledger)* | **+** Unpaid agency fees recovered from deposit *(if any)* | **+** Deposit funds applied to unpaid rent arrears, exit damages, or final water | **-** Full deposit liability cleared out of Pot 3 |
| **Agency Staff Payroll & Statutory Taxes** | **-** Gross salaries, employer statutory match & agent bonuses | **No effect** *(building caretakers billed to properties are deducted in Pot 2 expenses)* | **No effect** |

---

## 2. Two-Tier Configuration: Global Policy vs. Property Agreement

Before any automated calculation executes on the 10th, statutory tax rules and commercial commission terms are configured across two levels:

### Tier 1: Global Agency Policy Settings (`/director/settings` — Managed by Director)
* **KRA Monthly Rental Income (MRI) Rate ($r_{\text{mri}}$):** Default set to $7.5\%$ (`0.075`) on gross residential rent collected for resident landlords earning between $\text{KES } 288,000$ and $\text{KES } 15,000,000$ per year.
* **Agency VAT Registration Toggle (`vat_registered`) & Rate ($r_{\text{vat}}$):** Boolean switch (`True` / `False`) and statutory rate default set to $16\%$ (`0.16`). Applies strictly to agency commissions and letting fees—never to residential rent.
* **VAT Commission Calculation Mode:** `VAT_EXCLUSIVE` (adds $16\%$ VAT on top of the agreed commission rate) or `VAT_INCLUSIVE` (extracts VAT from the commission amount).
* **Default Commission Rate ($r_{\text{comm, default}}$):** Global fallback rate (e.g., $8\%$ or $10\%$) pre-filled when registering a new property.
* **Monthly Remittance Day:** Default set to the **10th** of every month at `00:05 EAT`.

### Tier 2: Property Management Agreement (`/agent/properties/new` & `/director/properties/[id]`)
Configured per building upon property registration (and locked behind Branch Manager/Director approval for any subsequent rate edits):
* **Landlord Legal & Tax Identity:** Landlord full name, **KRA PIN** (mandatory for tax schedules), and verified payout destination (**Bank EFT details** or **M-Pesa B2C phone number**).
* **Property Classification:** `RESIDENTIAL` vs. `COMMERCIAL` (commercial properties are excluded from $7.5\%$ MRI withholding).
* **Commission Model:**
  * `PERCENTAGE`: Agreed percentage $r_{\text{comm}, p}$ (typically $5\%$ to $12\%$) applied strictly to **cash rent actually collected**.
  * `FIXED`: Fixed monthly management fee $F_p$ in KES.
  * `MIXED`: Fixed base fee $F_p$ plus percentage $r_{\text{comm}, p}$ on rent collected.
* **KRA MRI Withholding Flag (`withhold_mri`):**
  * `True`: Legacy Real Estate acts as an appointed/authorized tax agent, deducts $7.5\%$ MRI from gross residential rent, and remits it to KRA under the Landlord's KRA PIN.
  * `False`: Landlord files and pays their own MRI tax on KRA eRITS; system deducts $\text{KES } 0$ and prints gross rent collected on their statement.

---

## 3. Complete Mathematical Formulas & Accounting Logic

Every calculation executes **property-by-property** first, rolls up by **Landlord KRA PIN**, and then aggregates to the **Branch** and **Agency** levels.

### 3.1 Gross Rent Collected for Property $p$ ($R_p$)
Calculated strictly from reconciled cash receipts in the target calendar month across both the **Monthly Ledger** and **Move-In Ledger** (excluding unpaid arrears, waived rent, and security/utility deposits):
$$R_p = \sum_{i=1}^{n} \text{MatchedRentPayments}_{p, i}$$

### 3.2 Management Commission ($C_p$)
Depending on Property $p$'s Management Agreement model:
$$C_p = \begin{cases} R_p \times r_{\text{comm}, p} & \text{if model is PERCENTAGE} \\ F_p & \text{if model is FIXED} \\ F_p + (R_p \times r_{\text{comm}, p}) & \text{if model is MIXED} \end{cases}$$

### 3.3 Output VAT on Management Commission ($V_p$)
When `vat_registered = True` in `/director/settings`:
$$V_p = \begin{cases} C_p \times r_{\text{vat}} & \text{if VAT\_EXCLUSIVE (where } r_{\text{vat}} = 0.16\text{)} \\ C_p - \left(\frac{C_p}{1 + r_{\text{vat}}}\right) & \text{if VAT\_INCLUSIVE} \\ 0 & \text{if vat\_registered = False} \end{cases}$$
*(Note: In `VAT_INCLUSIVE` mode, net agency commission earned becomes $\frac{C_p}{1 + r_{\text{vat}}}$, while total deduction from the landlord remains $C_p$.)*

### 3.4 KRA Monthly Rental Income Tax ($T_p$)
Computed on **gross residential rent collected** with zero expense deductions permitted under KRA rules:
$$T_p = \begin{cases} R_p \times r_{\text{mri}} & \text{if Property } p \text{ is RESIDENTIAL and } \texttt{withhold\_mri} = \text{True} \\ 0 & \text{if Property } p \text{ is COMMERCIAL or } \texttt{withhold\_mri} = \text{False} \end{cases}$$

### 3.5 Approved Calendar-Month Property Expenses ($E_p$)
Sum of all expenses assigned to `expense_period = TargetMonth` (calendar month `1st` to end-of-month), comprising recurring property costs (on-site caretaker salary billed to the building, security guards, garbage collection, common-area utilities) and landlord-approved maintenance/Fundi vendor bills:
$$E_p = \sum_{j=1}^{m} \text{ApprovedExpenses}_{p, j} + E_{\text{carry\_forward}, p}$$
where $E_{\text{carry\_forward}, p}$ is any unrecovered expense deficit carried over from the prior month.

### 3.6 Net Landlord Remittance Payout ($P_p$) & Deficit Carry-Forward
For `VAT_EXCLUSIVE` agreements:
$$P_{\text{raw}, p} = R_p - C_p - V_p - T_p - E_p$$
$$P_p = \max(0, \; P_{\text{raw}, p})$$
If heavy repairs cause $P_{\text{raw}, p} < 0$, the payout floors at $\text{KES } 0$ and the unrecovered shortfall carries forward automatically into next month's expenses:
$$E_{\text{next\_carry\_forward}, p} = \max(0, \; -P_{\text{raw}, p})$$

### 3.7 Move-Out Deposit Settlement Formula ($D_{\text{net}}$)
Executed when an Agent approves a Move-Out Inspection on the **Move-Out Ledger**:
$$D_{\text{net}} = (D_{\text{security}} + D_{\text{utility}}) - A_{\text{arrears}} - M_{\text{damages}} - U_{\text{final\_water}} + W_{\text{credits}}$$
* If $D_{\text{net}} > 0$: Accountant disburses $D_{\text{net}}$ from **Pot 3** to the tenant via M-Pesa B2C/bank, and transfers $(A_{\text{arrears}} + M_{\text{damages}} + U_{\text{final\_water}})$ from **Pot 3 $\rightarrow$ Pot 2**.
* If $D_{\text{net}} < 0$: Full deposit transfers **Pot 3 $\rightarrow$ Pot 2**, and the tenant's Move-Out Ledger displays `Balance Owed by Tenant` equal to $|D_{\text{net}}|$ payable via M-Pesa STK Push.

### 3.8 Agency Net Revenue & Monthly Operating Profit (Pot 1)
Across all properties $p \in \{1, \dots, N\}$ in Nairobi and Nakuru:
$$\text{Net Agency Earned Revenue} = \sum_{p=1}^{N} C_p + \sum \text{LettingFees}$$
$$\text{Total Output VAT Payable (KRA)} = \sum_{p=1}^{N} V_p + \text{VAT on Letting Fees}$$
$$\text{Agency Net Operating Profit} = \text{Net Agency Earned Revenue} - \text{Internal Staff Gross Payroll} - \text{Employer Statutory Contributions} - \text{Branch Office Overhead}$$

---

## 4. End-to-End Chronological Workflow (Step-by-Step)

| Stage & Timing | Where It Happens (Route) | User in Charge | Exact Process & System Actions |
| :--- | :--- | :--- | :--- |
| **Stage 0: Pre-Cycle Setup** *(Once at onboarding)* | `/director/settings` & `/agent/properties/new` | **Director** & **Property Officer** | Director locks global tax rates ($7.5\%$ MRI, $16\%$ VAT). Property Officer registers each building with Landlord KRA PIN, payout account, commission %, and `withhold_mri` flag. |
| **Stage 1: Monthly Billing & Collections** *(Day 1 to End of Month)* | `/tenant/billing`, `/agent/onboarding`, `/caretaker/checklists` & WhatsApp Bot | **Tenants**, **Caretakers** & **Property Officers** | • **1st (`00:00`):** Monthly invoices publish to Monthly Ledger.<br>• **1st–5th:** Tenants pay via M-Pesa/bank into **Pot 2**. New move-ins post to **Move-In Ledger** (rent $\rightarrow$ Pot 2; deposits $\rightarrow$ Pot 3).<br>• **6th+:** Late penalties apply unless waived via Maker-Checker.<br>• **30th (or Feb 27/28):** Caretakers log water readings; Billing Wizard drafts next month's bills. |
| **Stage 2: Reconciliation & Expense Cutoff** *(Day 1 to Day 9 at `23:59 EAT`)* | `/accountant/reconciliation` & `/accountant/expenses` | **Accountant** *(with **Landlords** approving repair quotes)* | • Accountant resolves any mistyped Paybill references in the **Unmatched M-Pesa Queue**.<br>• Accountant logs all calendar-month building expenses (`expense_period = TargetMonth`)—caretaker wages, security, garbage, and landlord-approved Fundi invoices.<br>• At `23:59` on the **9th**, the collection & expense window locks. |
| **Stage 3: Automated 10th Remittance Calculation** *(Day 10 at `00:05 EAT`)* | Background Celery Worker $\rightarrow$ `/accountant/remittances` | **Automated System Engine** | Scheduled job runs `generate_monthly_remittance_batch()`, calculating $R_p, C_p, V_p, T_p, E_p$, and $P_p$ for every property, grouping multi-property landlords, and saving the batch as `PENDING_REVIEW`. |
| **Stage 4: Maker Review & Submission** *(Day 10, ~09:00 EAT)* | `/accountant/remittances` | **Accountant** *(Maker)* | Accountant inspects the auto-calculated batch, verifies attached expense receipts and bank/M-Pesa payout targets, and clicks **Submit Batch for Approval**. |
| **Stage 5: Checker Sign-Off** *(Day 10, ~10:30 EAT)* | `/manager/approvals` | **Branch Manager** *(Checker)* | Branch Manager reviews property totals, deductions, and net payouts, then clicks **Approve Remittance Run**. System writes an immutable record to `AuditLog` and unlocks disbursement. |
| **Stage 6: Three-Pot Split, Payouts & Statements** *(Day 10, Afternoon)* | `/accountant/remittances` $\rightarrow$ `/landlord/statements` & `/director/financials` | **Accountant** *(triggers)* $\rightarrow$ **Celery Workers** *(execute)* | Accountant clicks **Execute Payouts**:<br>1. Double-entry journal transfers $C_p$ and $V_p$ from **Pot 2 $\rightarrow$ Pot 1**, moves $T_p$ to KRA MRI Payable, and clears $E_p$.<br>2. Triggers **M-Pesa B2C** transfers and generates the **Bulk Bank EFT CSV**.<br>3. Renders itemized **Landlord Statement PDFs** into MinIO (`legacy-private/statements/`), updates `/landlord/statements`, and sends SMS/Email alerts. |
| **Stage 7: Agency Staff Payroll** *(Day 9 – Day 10)* | `/accountant/expenses` (Payroll) & `/director/financials` | **Accountant** & **Director** | Funded strictly out of **Pot 1 (Agency Income)**, Accountant runs internal staff payroll (deducting PAYE, NSSF, SHIF, and Housing Levy), Director approves, and salaries + statutory deductions are remitted. |
| **Stage 8: KRA Tax Filing & Remittance** *(Day 10 – Day 17 for Appointed MRI; by Day 20 for VAT)* | `/accountant/tax-exports` $\rightarrow$ KRA eRITS & iTax/eTIMS | **Accountant** *(monitored by **Director**)* | 1. **KRA MRI (`7.5%`):** Accountant downloads the **KRA MRI Schedule** grouped **by Landlord KRA PIN**, declares and pays on **KRA eRITS / iTax** within 5 working days of deduction.<br>2. **Agency VAT (`16%`):** Accountant exports the **Output VAT Schedule** (backed by eTIMS invoices on commissions) and files/pays on **KRA iTax** by the **20th**.<br>3. Uploads KRA payment receipts to mark the period `Filed & Paid`. |

---

## 5. Worked End-to-End Case Study (Two-Property Agency)

Assume **Legacy Real Estate Agency** (`vat_registered = True` at $16\%$, $r_{\text{mri}} = 7.5\%$) is executing the **December 10th** remittance run for **November 1–30** collections across two properties:

### 5.1 Baseline Property & November Activity Data

1. **Property 1 — Kahawa Court Apartments (Nairobi Branch)**
   * **Landlord:** Peter Kamau (`KRA PIN: A001234567P` | Payout: **KCB Bank EFT**)
   * **Caretaker:** Joseph Mwangi ($\text{KES } 20,000/\text{month}$ billed to property expenses)
   * **Agreement Terms:** $r_{\text{comm}} = 8\%$ (`VAT_EXCLUSIVE`), `withhold_mri = True`
   * **November Cash Inflows:** $\text{KES } 375,000$ regular rent (Monthly Ledger) $+$ $\text{KES } 25,000$ move-in month rent from one new tenant (Move-In Ledger) $=$ **$\text{KES } 400,000$** in Pot 2. *(The new tenant's $\text{KES } 50,000$ security & utility deposits sit ring-fenced in Pot 3.)*
   * **Approved November Expenses:** $\text{KES } 20,000$ (Caretaker Joseph) $+$ $\text{KES } 15,000$ (landlord-approved plumbing repair) $+$ $\text{KES } 5,000$ (garbage/security) $=$ **$\text{KES } 40,000$**.

2. **Property 2 — Milimani Heights (Nakuru Branch)**
   * **Landlord:** Grace Wanjiku (`KRA PIN: A009876543W` | Payout: **M-Pesa B2C** `254712345678`)
   * **Caretaker:** Mary Njeri ($\text{KES } 15,000/\text{month}$ billed to property expenses)
   * **Agreement Terms:** $r_{\text{comm}} = 10\%$ (`VAT_EXCLUSIVE`), `withhold_mri = True`
   * **November Cash Inflows:** **$\text{KES } 250,000$** regular rent collected (Monthly Ledger) in Pot 2.
   * **Approved November Expenses:** $\text{KES } 15,000$ (Caretaker Mary) $+$ $\text{KES } 10,000$ (landlord-approved gate electrical repair) $=$ **$\text{KES } 25,000$**.

### 5.2 Automated December 10th Calculation Table

| Line Item & Formula | Property 1: Kahawa Court<br>*(Peter Kamau — `A001234567P`)* | Property 2: Milimani Heights<br>*(Grace Wanjiku — `A009876543W`)* | Agency-Wide Roll-Up<br>*(Nairobi + Nakuru)* |
| :--- | :--- | :--- | :--- |
| **Gross Rent Collected ($R_p$)** | $\text{KES } 400,000$ | $\text{KES } 250,000$ | **$\text{KES } 650,000$** |
| **Management Commission ($C_p = R_p \times r_{\text{comm}, p}$)** | $400,000 \times 0.08 = \text{KES } 32,000$ | $250,000 \times 0.10 = \text{KES } 25,000$ | **$\text{KES } 57,000$** *(Pot 2 $\rightarrow$ Pot 1)* |
| **16% VAT on Commission ($V_p = C_p \times 0.16$)** | $32,000 \times 0.16 = \text{KES } 5,120$ | $25,000 \times 0.16 = \text{KES } 4,000$ | **$\text{KES } 9,120$** *(Pot 2 $\rightarrow$ Pot 1 VAT)* |
| **7.5% KRA MRI Tax ($T_p = R_p \times 0.075$)** | $400,000 \times 0.075 = \text{KES } 30,000$ | $250,000 \times 0.075 = \text{KES } 18,750$ | **$\text{KES } 48,750$** *(Pot 2 $\rightarrow$ KRA eRITS)* |
| **Approved Expenses ($E_p$)** | $\text{KES } 40,000$ | $\text{KES } 25,000$ | **$\text{KES } 65,000$** *(Caretakers & Fundis)* |
| **Net Landlord Payout ($P_p = R_p - C_p - V_p - T_p - E_p$)** | **$\text{KES } 292,880$** *(KCB Bank EFT)* | **$\text{KES } 177,250$** *(M-Pesa B2C)* | **$\text{KES } 470,130$** *(Total Disbursed)* |

### 5.3 Post-Approval Execution & KRA Filing Outcomes
* **Pot 3 Balance:** Remains untouched at **$\text{KES } 50,000$** in the Custodial Deposit Bank Account.
* **Landlord Disbursements (Dec 10):** Grace Wanjiku receives **$\text{KES } 177,250$** via M-Pesa B2C; Peter Kamau receives **$\text{KES } 292,880$** via KCB Bank Bulk EFT. Both download their itemized November Statement PDFs on `/landlord/statements`.
* **Pot 1 Operating Funds (Dec 10):** Agency earns **$\text{KES } 57,000$** net commission revenue (used alongside letting fees and other portfolio buildings to pay internal office staff salaries and statutory payroll taxes).
* **KRA MRI Remittance (By Dec 17 on KRA eRITS):** Accountant remits **$\text{KES } 48,750$** itemized by Landlord KRA PIN ($\text{KES } 30,000$ credited to `A001234567P`; $\text{KES } 18,750$ credited to `A009876543W`).
* **KRA VAT Remittance (By Dec 20 on KRA iTax):** Accountant files eTIMS commission invoices and pays **$\text{KES } 9,120$** Output VAT under Legacy Real Estate's KRA PIN.

---

## 6. Page-by-Page UI & Functional Blueprint

Every page below connects directly to the automated calculation and ledger engine:

### 6.1 Director Policy Settings (`/director/settings`)
* **Owner:** Director
* **Required UI Components:**
  * **Tax Configuration Form:** Inputs for `MRI Tax Rate (%)` (default `7.5`), `VAT Registered` toggle, `VAT Rate (%)` (default `16.0`), and `Commission VAT Mode` selector (`VAT-Exclusive` vs. `VAT-Inclusive`).
  * **Default Commercial Rules:** Inputs for `Default Management Commission (%)`, `Default Letting Fee (%)`, `Monthly Remittance Day` (default `10`), and `Late Penalty Grace Period` (default `5th`).
  * **Audit Banner:** Displays last modified timestamp and actor; saving writes an immutable entry to `AuditLog`.

### 6.2 Property Management Agreement Setup (`/agent/properties/new` & `/director/properties/[id]`)
* **Owner:** Property Officer (creation) / Branch Manager or Director (rate edits)
* **Required UI Components:**
  * **Landlord & Tax Block:** Landlord selector, auto-displayed **KRA PIN**, `Property Type` (`Residential` vs. `Commercial`), and `Withhold KRA MRI Tax` switch.
  * **Commission & Payout Block:** `Commission Model` (`Percentage`, `Fixed`, `Mixed`), `Commission Rate / Fixed Amount`, `Payout Method` (`Bank EFT` vs. `M-Pesa B2C`), and verified account/phone fields.
  * **Default Handover Items Repeater:** Optional list of keys/gate cards issued at move-in (left blank for properties where tenants supply their own padlocks).

### 6.3 Accountant Payments & Reconciliation (`/accountant/reconciliation`)
* **Owner:** Accountant
* **Required UI Components:**
  * **Three-Ledger Filter Tabs:** View entries across **Monthly Ledger**, **Move-In Ledger** (showing the 3-way split and downloadable Move-In Receipt PDFs), and **Move-Out Ledger** (showing deposit settlement statuses).
  * **Unmatched M-Pesa Queue:** Table of C2B payments with mistyped account numbers, fuzzy-match unit suggestions by payer phone, and one-click **Allocate to Unit** action.
  * **Bank Statement Importer & Pre-Cutoff Readiness Badge:** CSV/MT940 upload tool plus a countdown banner showing unresolved items before the **9th at `23:59`** remittance lock.

### 6.4 Accountant Expenses & Vendor Bills (`/accountant/expenses`)
* **Owner:** Accountant
* **Required UI Components:**
  * **Expense Entry Modal:** Fields for `Property`, `Expense Category` (Caretaker Salary, Security, Garbage, Maintenance/Fundi, Common Utility), `Amount (KES)`, `Incurred Date`, `Target Remittance Period (expense_period)`, and invoice/receipt upload to MinIO.
  * **Approval Status Gate:** Links maintenance expenses to Landlord-approved repair tickets so unapproved repairs above threshold cannot be deducted from a landlord's remittance.

### 6.5 Accountant Remittance Run Builder & Executor (`/accountant/remittances`)
* **Owner:** Accountant (*Maker*)
* **Required UI Components:**
  * **Run Selector & Summary Header:** Displays collection period, branch filter, `Gross Rent Collected`, `Total Commission`, `Total VAT`, `Total MRI Withheld`, `Total Expenses`, and `Net Payout`.
  * **Property-by-Property Breakdown Table:** Expandable rows showing each property's exact calculation (including any prior-month expense deficit carry-forward) and attached expense receipts.
  * **Workflow Action Buttons:** **Submit Batch for Approval** (sends to Branch Manager), **Export Bulk Bank EFT CSV**, and **Trigger M-Pesa B2C Payouts** (enabled *only* after Manager approval).

### 6.6 Branch Manager Approvals Queue (`/manager/approvals`)
* **Owner:** Branch Manager (*Checker*)
* **Required UI Components:**
  * **Categorized Approval Tabs:** `Landlord Remittance Runs`, `Move-Out Deposit Refunds`, `Waivers & Credit Notes`, and `Commission / Rent Rate Edits`.
  * **Evidence Inspector Drawer:** Displays property remittance math, Caretaker exit inspection photos, or waiver justifications side-by-side.
  * **Maker-Checker Decision Bar:** **Approve** and **Reject** buttons with mandatory reason note; enforces `approver_id != preparer_id` and blocks self-approval on multi-role staff accounts.

### 6.7 Landlord Statements Portal (`/landlord/statements`)
* **Owner:** Landlord (Read-Only)
* **Required UI Components:**
  * **Monthly Statement Archive:** Filterable by month and property, displaying `Gross Rent Billed`, `Gross Rent Collected`, `Arrears`, `Commission & VAT`, `Itemized Expenses`, `KRA MRI Withheld` (or `Self-Filed` note), `Net Payout`, and payout transaction reference.
  * **One-Click Statement PDF Download:** Serves the official monthly remittance PDF from MinIO (`legacy-private/statements/`).

### 6.8 Accountant KRA Tax & Exports (`/accountant/tax-exports`)
* **Owner:** Accountant
* **Required UI Components:**
  * **KRA MRI Withholding Schedule Table:** Grouped strictly **by Landlord KRA PIN** showing `Landlord Name`, `KRA PIN`, `Property`, `Gross Residential Rent Collected`, `7.5% MRI Tax Deducted`, and `5-Working-Day Filing Deadline`, with **Export eRITS CSV/Excel**.
  * **Agency 16% Output VAT Schedule:** Lists commission and letting fee billings with `Net Fee`, `16% Output VAT`, and eTIMS invoice references, with **Export iTax VAT CSV**.
  * **Filing Proof Uploader:** Uploads KRA payment slips/acknowledgements and marks the tax period `Filed & Paid`.

### 6.9 Director Financials Executive Dashboard (`/director/financials`)
* **Owner:** Director
* **Required UI Components:**
  * **Filter Bar:** `Period (Month/Range)` and `Branch` (`All` | `Nairobi` | `Nakuru`).
  * **Three-Pot Solvency Cards:** Real-time cash balances for **Pot 1 (Agency Operating Income)**, **Pot 2 (Landlord Trust Funds Held)**, and **Pot 3 (Tenant Deposits Held in Trust)**.
  * **Executive KPI & Profit Cards:** `Gross Rent Collected vs. Expected`, `Net Agency Commission Revenue`, `Agency Net Operating Profit` (after staff payroll), `Total Landlord Payouts Disbursed`, and `Active Portfolio Arrears`.
  * **KRA Tax Compliance & Remittance Audit Table:** Live status badges (`Pending`, `Approved`, `Disbursed`, `Filed & Paid`) for both branches with drill-down into any property statement or audit log entry.

---

## 7. Recommended Implementation Sequence

1. **Step 1 — Core Financial Engine & Database Models (Backend):**
   * Implement the `LedgerPot` (`AGENCY_INCOME`, `LANDLORD_TRUST`, `DEPOSIT_TRUST`), `SubLedgerType` (`MOVE_IN`, `MONTHLY`, `MOVE_OUT`), `PolicySettings`, `ManagementAgreement`, `PropertyExpense` (with `expense_period`), and `RemittanceRun` / `RemittanceLine` models.
   * Implement the dynamic billing cutoff task (`30th` of month; `Feb 28` on leap years / `Feb 27` on standard years) and the `10th at 00:05 EAT` Celery Beat remittance calculator.
2. **Step 2 — Accountant Portal (`/accountant/*`):**
   * Wire up `/accountant/reconciliation`, `/accountant/expenses`, `/accountant/remittances` (Maker submission + Bank CSV / M-Pesa B2C execution), and `/accountant/tax-exports` (per-Landlord KRA PIN MRI schedule + VAT schedule).
3. **Step 3 — Branch Manager Portal (`/manager/*`):**
   * Wire up `/manager/approvals` (Checker sign-off for remittance runs, move-out deposit refunds, and waivers) and enforce Maker-Checker and multi-role self-approval permissions across the API.
4. **Step 4 — Director Financials & Landlord Statements (`/director/financials` & `/landlord/statements`):**
   * Connect the finalized Three-Pot roll-ups, KRA tax filing statuses, and PDF statement downloads.