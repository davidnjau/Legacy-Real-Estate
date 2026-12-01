# Legacy Real Estate Agency

## System Architecture & Operational Workflow: Multi-Role Identity & On-Demand Role Linking

## Identity and access model

The application uses Django's `User` for authentication and a one-to-one `UserProfile` for shared identity and account information, including the person's name, normalized phone number, identity number, branch associations, and authenticator settings.

An `AgencyMembership` connects a profile to an agency. It holds the agency-specific roles, branch scope, and active state. A profile can have different roles or memberships across agencies. Where a user has role-bearing agency memberships, role checks use active memberships in active agencies; legacy accounts without role-bearing memberships can still be checked through Django groups.

The implemented role names are Director (`Super Admin (Director)`), Branch Manager, Accountant, Property Officer / Agent, Land Sales Agent, Caretaker, Landlord (portal), Tenant (portal), and Land Buyer (portal).

Tenant and landlord portal records are distinct records linked to their portal users. Caretaker access is represented by the Caretaker role, invitations, and active property assignments; there is no separate `CaretakerProfile` model. Branch and property access is enforced by the relevant agency membership, branch scope, role, and assignment checks.

## Staff provisioning by a Director

1. A Director provisions staff for their agency, selecting one or more eligible staff roles (Branch Manager, Accountant, Property Officer / Agent, or Land Sales Agent) and one or more branches in that agency.
2. A new staff account is created inactive, assigned an agency membership and branch scope, and sent an activation email with a time-limited code and activation instructions. The staff member sets a password to activate the account.
3. An existing active account can be linked when it is explicitly selected, its identity details match, and it is already associated with the agency. Its agency membership receives the selected roles and branches, and a role-added SMS is queued. Existing credentials are retained.
4. Staff access is scoped to the membership's active state, agency, branches, and roles. Directors can manage agency staff access; suspension deactivates the agency membership rather than deleting the user's identity.

## Linking portal roles during property-officer onboarding

The tenant, landlord, and caretaker forms can search existing agency accounts. Search requires at least two characters and matches name, email, phone, or identity number. Results are active accounts associated with the selected agency; the form excludes accounts that already have the target role or record where configured. A result is selected explicitly. The server independently validates the selected account and its identity and agency association.

The picker does not search every account in the system, and an unselected duplicate does not trigger an automatic prompt to link it. Conflicting account details or duplicate contact information are rejected for correction.

### Tenant and move-in

1. The property officer records tenant/contact and move-in details against a branch, property, unit, and move-in settlement. The form supports individual and company tenants, identity information, supporting identity documents, payment details, and an assigned caretaker for the move-in inspection.
2. An existing account may be selected to link the tenant role. It must be active, associated with the agency, and have matching email and phone details. If a tenant record already exists, its KYC details must match the move-in record. The tenant role is added to the agency membership and the tenant record is linked to that user.
3. If no account is linked, the system creates the tenant's portal account and membership when it creates or activates the tenancy. The new account is provisioned without a usable password, so a password is not silently assigned or disclosed.
4. Move-in activation and the welcome SMS are gated on the full required move-in balance and deposits being paid and an expected move-in date being present. A caretaker handover/inspection task is created when assigned; its notification is queued separately. When an existing account is linked, the tenant account-link SMS is queued instead of sending a new-account welcome SMS.
5. The tenant can access the portal using the available sign-in flow, including phone OTP. Messaging failures are surfaced in the onboarding result; a saved tenant or tenancy does not imply that an SMS was delivered.

### Landlord account and property linking

1. The property officer selects a branch, enters landlord identity and KRA details, records a verified payout destination, and may assign an unassigned property in that branch.
2. An existing active agency account can be selected. Its name, email, phone, and recorded identity must match the landlord details, and it must already be associated with the agency.
3. The landlord record is linked to the account, the landlord portal role is added to the agency membership, and the branch association is recorded. New landlord accounts are provisioned without a usable password; an activation code is sent by SMS for phone verification. Existing active accounts retain their credentials.
4. Landlords sign in through the web portal; the onboarding UI directs them to phone verification and states that landlords do not use the WhatsApp bot. Property assignment is optional and is restricted to properties in the selected branch that are not assigned to another landlord.

### Caretaker invitation and assignment

1. The property officer selects one or more properties in their accessible scope and supplies the caretaker's identity and contact details.
2. If an existing account is selected, it must be active, associated with each relevant agency, and match the caretaker's name, email, phone, and identity. The Caretaker role and active property assignments are then added immediately; no new-account activation invitation is required.
3. Otherwise, the system creates an invitation with an expiry, activation link, and one-time code delivered by email. The caretaker completes activation to obtain access. Active assignments determine which properties are available in the caretaker portal.

## Web sign-in and workspace selection

After sign-in, a user with one available role is normally routed directly to that workspace. A user with multiple roles can choose a workspace at `/workspace`; supported workspaces include Director, Branch Manager, Accountant, Property Officer, Land Sales Agent, Caretaker, Landlord, Tenant, and Land Buyer. Portal navigation exposes “Switch workspace” where multiple workspaces are available.

Staff access can require a fresh staff sign-in even when the account also has a non-staff role. Finance roles additionally require the configured authenticator check. A role shown in the workspace selector does not bypass the server-side agency, branch, role, or resource-level authorization checks.

## WhatsApp identity and role selection

The WhatsApp bot uses a verified WhatsApp contact linked to the relevant tenant record and/or user account. Its implemented role discovery exposes Tenant and Caretaker roles; it does not offer staff workspaces, and the landlord onboarding flow is web-only.

If a verified contact has both supported roles, the bot presents interactive role choices. “Switch role” (or “switch”) returns to the role chooser. The active role and conversation flow are stored in the database-backed `ConversationState`; conversations idle beyond five minutes restart from the greeting. Role selection controls the bot menu but does not replace the identity verification or authorization checks for individual actions.

## Self-service and approval safeguards

Self-approval restrictions are enforced by operation-specific server checks, not by a single universal middleware rule. Implemented examples include blocking staff actions on their own tenancy lifecycle, financial, and approval matters; preventing a move-out settlement preparer from reviewing that settlement; preventing a waiver requester from approving their own waiver; and preventing a remittance preparer from approving their own landlord remittance. These safeguards do not establish a universal requirement that every action be reviewed by a Branch Manager.
