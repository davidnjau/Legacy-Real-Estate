'use client';

import { FormEvent, useCallback, useEffect, useState } from 'react';
import {
  ArrowDownToLine,
  Building2,
  CheckCircle2,
  ClipboardList,
  CircleAlert,
  FileSpreadsheet,
  Landmark,
  LayoutDashboard,
  LoaderCircle,
  Receipt,
  RefreshCw,
  ShieldCheck,
  Upload,
} from 'lucide-react';
import Link from 'next/link';
import TaxExportsPanel from './TaxExportsPanel';
import AccountantFinancePanel from './AccountantFinancePanel';
import SignOutButton from '../auth/SignOutButton';
import { PortalSectionBanner } from '../property-officer/PortalUI';
import { ResponsivePortalSidebar } from '../ui/ResponsivePortalSidebar';
import { AgencyBrand } from '../brand/AgencyBrand';
import { PortalNavigationToggle } from '../ui/PortalNavigation';

type PaymentSuggestion = { tenant_id: number; tenant: string; reason: string };
type Payment = {
  id: number;
  amount: string;
  reference: string;
  payer_phone: string;
  account_reference: string;
  received_at: string;
  status: string;
  allocated_amount: string;
  suggestions: PaymentSuggestion[];
};
type InvoiceCandidate = {
  id: number;
  number: string;
  tenant: string;
  property: string;
  period_start: string;
  period_end: string;
  outstanding: string;
};
type PropertyOption = {
  id: number;
  name: string;
  branch_id?: number;
  branch__name?: string;
};
type Expense = {
  id: number;
  property_id: number;
  category: string;
  description: string;
  amount: string;
  effective_from: string;
  expense_period: string | null;
  receipt_available: boolean;
  submitted_by: number;
  status: string;
  rejection_reason: string | null;
  payment_reference: string | null;
  requires_landlord_approval: boolean;
};
type Remittance = {
  id: number;
  landlord: { id: number; name: string };
  branch_id: number;
  branch_name: string;
  period_start: string;
  period_end: string;
  summary: Record<string, string>;
  properties: RemittanceProperty[];
  status: string;
  rejection_reason: string;
  payout_reference: string | null;
  payout_date: string | null;
};
type RemittanceProperty = {
  property_id: number;
  property?: string;
  property_name?: string;
  base_rent_collected?: string;
  collected_invoice_allocations?: string;
  commission_amount?: string;
  expenses_amount?: string;
  maintenance_costs?: string;
  vat_amount?: string;
  mri_withheld?: string;
  mri_due?: string;
  opening_deficit?: string;
  closing_deficit?: string;
  net_payout?: string;
};
type LedgerPayment = { id: number; reference: string; amount: string; received_at: string };
type MonthlyLedgerRow = {
  tenancy_id: number;
  property_name: string;
  branch_name: string;
  unit_code: string;
  tenant_name: string;
  invoice_numbers: string[];
  expected: string;
  paid: string;
  remaining: string;
  status: string;
  payments: LedgerPayment[];
};
type MonthlyInvoiceRecord = {
  id: number;
  invoice_number: string;
  property_id: number;
  property_name: string;
  branch_name: string;
  unit_code: string;
  tenant_name: string;
  period_start: string;
  due_date: string;
  total: string;
  paid: string;
  waived: string;
  balance: string;
  status: string;
};
type MoveInLedgerRow = {
  id: number;
  invoice_number: string;
  property_id: number;
  property_name: string;
  unit_code: string;
  tenant_name: string;
  period_start: string;
  rent_and_utilities: string;
  security_deposit: string;
  utility_deposits: string;
  paid: string;
  balance: string;
  payment_status: string;
  payments: LedgerPayment[];
};
type MoveOutLedgerRow = {
  id: number;
  number: string;
  issued_at: string;
  property_id: number;
  property_name: string;
  unit_code: string;
  tenant_name: string;
  refund_amount: string;
  status: string;
  deduction_from_deposit: string;
  payout_reference: string | null;
  payout_date: string | null;
};
type OperationalLedger = {
  month: string;
  summary: Record<string, string | number>;
  ledger: Array<MonthlyLedgerRow | MoveInLedgerRow | MoveOutLedgerRow>;
  invoice_records?: MonthlyInvoiceRecord[];
};
type FilterableLedgerRow = MonthlyInvoiceRecord | MoveInLedgerRow | MoveOutLedgerRow;
type StatementRow = {
  id: number;
  row_number: number;
  transaction_date: string | null;
  reference: string;
  account_reference: string;
  payer_phone: string;
  amount: string | null;
  status: string;
  validation_error: string;
  payment_id: number | null;
};
type Statement = {
  id: number;
  filename: string;
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  rows: StatementRow[];
};
type StatementReconciliation = {
  row_counts: Record<string, number>;
  totals: Record<string, string>;
};
type Reconciliation = {
  from: string;
  to: string;
  totals: Record<string, string>;
  channels: Record<string, Record<string, string>>;
};
type RemittanceResponse = { landlords: PropertyOption[]; remittances: Remittance[] };

const money = new Intl.NumberFormat('en-KE', {
  style: 'currency',
  currency: 'KES',
  maximumFractionDigits: 2,
});
const today = () => new Date().toISOString().slice(0, 10);
const firstOfMonth = () => `${today().slice(0, 7)}-01`;
const previousMonth = () => {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Africa/Nairobi',
    year: 'numeric',
    month: '2-digit',
  }).formatToParts(new Date());
  const year = Number(parts.find((part) => part.type === 'year')?.value);
  const month = Number(parts.find((part) => part.type === 'month')?.value);
  const previous = new Date(Date.UTC(year, month - 2, 1));
  return `${previous.getUTCFullYear()}-${String(previous.getUTCMonth() + 1).padStart(2, '0')}`;
};

function nextAccountingCutoff() {
  const now = new Date();
  const dateParts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Africa/Nairobi',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(now);
  const year = Number(dateParts.find((part) => part.type === 'year')?.value);
  const month = Number(dateParts.find((part) => part.type === 'month')?.value);
  const timestamp = Date.UTC(year, month - 1, 9, 21, 5);
  return now.getTime() < timestamp ? timestamp : Date.UTC(year, month, 9, 21, 5);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { credentials: 'same-origin', ...init });
  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new Error(`The server returned an invalid response (${response.status}).`);
  }
  if (!response.ok) {
    const message =
      payload && typeof payload === 'object' && 'error' in payload &&
      typeof payload.error === 'string'
        ? payload.error
        : `Request failed (${response.status}).`;
    throw new Error(message);
  }
  return payload as T;
}

function postJson(body: object): RequestInit {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  };
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="grid gap-1.5 text-xs font-semibold text-slate-600">
      {label}
      {children}
    </label>
  );
}

const inputClass =
  'w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-emerald-700 focus:ring-2 focus:ring-emerald-700/15';
const buttonClass =
  'inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-800 px-3 py-2 text-sm font-bold text-white transition hover:bg-emerald-900 disabled:cursor-not-allowed disabled:opacity-50';
const secondaryButtonClass =
  'inline-flex items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50';

type AccountantTab = 'reconciliation' | 'expenses' | 'remittances' | 'tax' | 'reports';
const ACCOUNTANT_NAV: Array<{ id: AccountantTab; label: string; href: string; icon: typeof LayoutDashboard }> = [
  { id: 'reconciliation', label: 'Collections & reconciliation', href: '/accountant/reconciliation', icon: FileSpreadsheet },
  { id: 'remittances', label: 'Landlord remittances', href: '/accountant/remittances', icon: Building2 },
  { id: 'expenses', label: 'Expenses & deposits', href: '/accountant/expenses-deposits', icon: Receipt },
  { id: 'tax', label: 'KRA tax & exports', href: '/accountant/tax-exports', icon: ShieldCheck },
  { id: 'reports', label: 'Financial reports', href: '/accountant/reports', icon: ClipboardList },
];
const ACCOUNTANT_SECTION_COPY: Record<AccountantTab, { eyebrow: string; title: string; description: string }> = {
  reconciliation: {
    eyebrow: 'Finance · Collections',
    title: 'Collections & reconciliation.',
    description: 'Review the operational ledgers, match unmatched receipts, import bank statements, and close daily cash and cheque collections.',
  },
  remittances: {
    eyebrow: 'Finance · Landlord payments',
    title: 'Landlord remittances.',
    description: 'Review property calculations, prepare remittance statements for Manager approval, and record payout evidence.',
  },
  expenses: {
    eyebrow: 'Finance · Expenses & deposits',
    title: 'Expenses & deposit trust.',
    description: 'Manage property expenses, approved tenant deposit refunds, and outstanding move-out shortfalls.',
  },
  tax: {
    eyebrow: 'Finance · Tax compliance',
    title: 'KRA tax & accounting exports.',
    description: 'Review landlord MRI and agency VAT schedules, maintain eTIMS references, and record filing evidence.',
  },
  reports: {
    eyebrow: 'Finance · Statements & audit',
    title: 'Financial statements & audit reports.',
    description: 'Review three-pot solvency, rent roll and arrears ageing, tenant deposits held, and agency operating results.',
  },
};

export default function AccountantWorkflowDesk({
  initialTab = 'reconciliation',
}: {
  initialTab?: AccountantTab;
}) {
  const [activeTab] = useState<AccountantTab>(initialTab);
  const [reconciliationPanel, setReconciliationPanel] = useState<'ledger' | 'payments' | 'bank' | 'cash'>('ledger');
  const [ledgerType, setLedgerType] = useState<'monthly' | 'move-in' | 'move-out'>('monthly');
  const [ledgerMonth, setLedgerMonth] = useState(() => today().slice(0, 7));
  const [ledgerSearch, setLedgerSearch] = useState('');
  const [ledgerProperty, setLedgerProperty] = useState('');
  const [ledgerStatus, setLedgerStatus] = useState('');
  const [ledgerMinAmount, setLedgerMinAmount] = useState('');
  const [ledgerMaxAmount, setLedgerMaxAmount] = useState('');
  const [operationalLedger, setOperationalLedger] = useState<OperationalLedger | null>(null);
  const [ledgerLoading, setLedgerLoading] = useState(false);
  const [ledgerError, setLedgerError] = useState<string | null>(null);
  const [remittanceMonth, setRemittanceMonth] = useState(previousMonth);
  const [remittanceBranch, setRemittanceBranch] = useState('all');
  const [remittanceLandlord, setRemittanceLandlord] = useState('');
  const [remittanceStatus, setRemittanceStatus] = useState('');
  const [remittanceSearch, setRemittanceSearch] = useState('');
  const [remittanceMinNet, setRemittanceMinNet] = useState('');
  const [remittanceMaxNet, setRemittanceMaxNet] = useState('');
  const [payments, setPayments] = useState<Payment[]>([]);
  const [properties, setProperties] = useState<PropertyOption[]>([]);
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [expenseSearch, setExpenseSearch] = useState('');
  const [expenseProperty, setExpenseProperty] = useState('');
  const [expenseCategory, setExpenseCategory] = useState('');
  const [expenseStatus, setExpenseStatus] = useState('');
  const [expenseFrom, setExpenseFrom] = useState('');
  const [expenseTo, setExpenseTo] = useState('');
  const [expenseMinAmount, setExpenseMinAmount] = useState('');
  const [expenseMaxAmount, setExpenseMaxAmount] = useState('');
  const [remittances, setRemittances] = useState<Remittance[]>([]);
  const [landlords, setLandlords] = useState<PropertyOption[]>([]);
  const [currentUserId, setCurrentUserId] = useState<number | null>(null);
  const [reconciliation, setReconciliation] = useState<Reconciliation | null>(null);
  const [statement, setStatement] = useState<Statement | null>(null);
  const [statementReconciliation, setStatementReconciliation] = useState<StatementReconciliation | null>(null);
  const [candidates, setCandidates] = useState<Record<number, InvoiceCandidate[]>>({});
  const [selectedInvoices, setSelectedInvoices] = useState<Record<number, string>>({});
  const [allocationAmounts, setAllocationAmounts] = useState<Record<number, string>>({});
  const [loadingCandidates, setLoadingCandidates] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [reportFrom, setReportFrom] = useState(today);
  const [reportTo, setReportTo] = useState(today);

  const loadData = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [paymentData, propertyData, expenseData, remittanceData, userData, report] =
        await Promise.all([
          request<{ payments: Payment[] }>('/api/accountant/workflows/payments/unmatched'),
          request<{ properties: PropertyOption[] }>('/api/accountant/workflows/properties'),
          request<{ expenses: Expense[] }>('/api/accountant/workflows/property-expenses'),
          request<RemittanceResponse>('/api/landlord/remittances'),
          request<{ user: { id: number } }>('/api/auth/me'),
          request<Reconciliation>(
            `/api/accountant/workflows/payments/daily-reconciliation?from=${reportFrom}&to=${reportTo}`,
          ),
        ]);
      setPayments(paymentData.payments);
      setProperties(propertyData.properties);
      setExpenses(expenseData.expenses);
      setRemittances(remittanceData.remittances);
      setLandlords(remittanceData.landlords);
      setCurrentUserId(userData.user.id);
      setReconciliation(report);
    } catch (loadFailure) {
      setLoadError(loadFailure instanceof Error ? loadFailure.message : 'Unable to load Accountant workflows.');
    } finally {
      setLoading(false);
    }
  }, [reportFrom, reportTo]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    if (activeTab !== 'reconciliation') return;
    let cancelled = false;
    const endpoints = {
      monthly: '/api/property-officer/monthly-ledger',
      'move-in': '/api/property-officer/move-in-ledger',
      'move-out': '/api/property-officer/move-out-ledger',
    } as const;
    setLedgerLoading(true);
    setLedgerError(null);
    request<OperationalLedger>(
      `${endpoints[ledgerType]}?month=${encodeURIComponent(ledgerMonth)}`,
    )
      .then((result) => {
        if (!cancelled) setOperationalLedger(result);
      })
      .catch((failure) => {
        if (!cancelled) {
          setLedgerError(
            failure instanceof Error ? failure.message : 'Unable to load the operational ledger.',
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLedgerLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeTab, ledgerMonth, ledgerType]);

  async function refreshReconciliation(event?: FormEvent) {
    event?.preventDefault();
    setError(null);
    try {
      const report = await request<Reconciliation>(
        `/api/accountant/workflows/payments/daily-reconciliation?from=${reportFrom}&to=${reportTo}`,
      );
      setReconciliation(report);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Unable to load reconciliation totals.');
    }
  }

  async function loadCandidates(paymentId: number) {
    setLoadingCandidates(paymentId);
    setError(null);
    try {
      const result = await request<{ invoices: InvoiceCandidate[] }>(
        `/api/accountant/workflows/payments/allocation-candidates?payment_id=${paymentId}`,
      );
      setCandidates((current) => ({ ...current, [paymentId]: result.invoices }));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Unable to load invoices for matching.');
    } finally {
      setLoadingCandidates(null);
    }
  }

  async function allocatePayment(paymentId: number, endpoint?: string) {
    const invoiceId = selectedInvoices[paymentId];
    const amount = allocationAmounts[paymentId];
    if (!invoiceId || !amount || Number(amount) <= 0) {
      setError('Choose an outstanding invoice and enter a positive allocation amount.');
      return;
    }
    setWorking(`payment-${paymentId}`);
    setError(null);
    try {
      await request(endpoint || `/api/accountant/workflows/payments/${paymentId}/allocate`, postJson({
        invoice_id: Number(invoiceId),
        amount,
      }));
      setFeedback('Payment allocation recorded.');
      setSelectedInvoices((current) => ({ ...current, [paymentId]: '' }));
      await loadData();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Unable to allocate this payment.');
    } finally {
      setWorking(null);
    }
  }

  async function importStatement(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = (new FormData(form).get('file')) as File | null;
    if (!file || file.size === 0) {
      setError('Choose a CSV or MT940 bank statement to import.');
      return;
    }
    setWorking('statement-import');
    setError(null);
    setFeedback(null);
    try {
      const body = new FormData();
      body.append('file', file);
      const result = await request<{ statement: { id: number; filename: string } }>(
        '/api/accountant/workflows/bank-statements/import',
        { method: 'POST', body },
      );
      const [detail, report] = await Promise.all([
        request<{ statement: Statement }>(`/api/accountant/workflows/bank-statements/${result.statement.id}`),
        request<StatementReconciliation>(`/api/accountant/workflows/bank-statements/${result.statement.id}/reconciliation`),
      ]);
      setStatement(detail.statement);
      setStatementReconciliation(report);
      setFeedback(`Imported ${result.statement.filename}. Review invalid and unmatched rows below.`);
      form.reset();
      await loadData();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Unable to import this statement.');
    } finally {
      setWorking(null);
    }
  }

  async function matchStatementRow(row: StatementRow) {
    if (!row.payment_id) return;
    await allocatePayment(
      row.payment_id,
      `/api/accountant/workflows/bank-statement-rows/${row.id}/match`,
    );
    if (statement) {
      try {
        const [detail, report] = await Promise.all([
          request<{ statement: Statement }>(`/api/accountant/workflows/bank-statements/${statement.id}`),
          request<StatementReconciliation>(`/api/accountant/workflows/bank-statements/${statement.id}/reconciliation`),
        ]);
        setStatement(detail.statement);
        setStatementReconciliation(report);
      } catch (failure) {
        setError(failure instanceof Error ? failure.message : 'The row matched, but the statement could not be refreshed.');
      }
    }
  }

  async function createExpense(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const receipt = data.get('receipt') as File | null;
    const body = {
      property_id: Number(data.get('property_id')),
      category: String(data.get('category') || ''),
      description: String(data.get('description') || ''),
      amount: String(data.get('amount') || ''),
      recurrence: String(data.get('recurrence') || 'one_off'),
      effective_from: String(data.get('effective_from') || ''),
      expense_period: data.get('expense_period')
        ? `${String(data.get('expense_period'))}-01`
        : '',
    };
    setWorking('expense-create');
    setError(null);
    setFeedback(null);
    let createdExpenseId: number | null = null;
    try {
      const result = await request<{ expense: Expense }>(
        '/api/accountant/workflows/property-expenses/create',
        postJson(body),
      );
      createdExpenseId = result.expense.id;
      if (receipt && receipt.size > 0) {
        const receiptBody = new FormData();
        receiptBody.append('receipt', receipt);
        await request<{ expense: Expense }>(
          `/api/accountant/workflows/property-expenses/${result.expense.id}/receipt`,
          { method: 'POST', body: receiptBody },
        );
      }
      setFeedback(
        receipt && receipt.size > 0
          ? 'Expense submitted with its receipt evidence.'
          : 'Expense submitted. Attach receipt evidence before it can be approved.',
      );
      form.reset();
      await loadData();
    } catch (failure) {
      const reason = failure instanceof Error ? failure.message : 'Unable to submit the expense.';
      setError(
        createdExpenseId
          ? `Expense #${createdExpenseId} was created, but follow-up receipt handling failed: ${reason}`
          : reason,
      );
      if (createdExpenseId) await loadData();
    } finally {
      setWorking(null);
    }
  }

  async function approveExpense(expense: Expense) {
    setWorking(`expense-${expense.id}`);
    setError(null);
    try {
      await request(
        `/api/accountant/workflows/property-expenses/${expense.id}/approval`,
        postJson({ approved: true }),
      );
      setFeedback(`Expense #${expense.id} approved.`);
      await loadData();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Unable to approve the expense.');
    } finally {
      setWorking(null);
    }
  }

  async function recordExpensePayment(event: FormEvent<HTMLFormElement>, expense: Expense) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const paymentReference = String(data.get('payment_reference') || '').trim();
    if (!paymentReference) {
      setError('Enter the reference for the manually completed expense payment.');
      return;
    }
    setWorking(`expense-${expense.id}`);
    setError(null);
    try {
      await request(
        `/api/accountant/workflows/property-expenses/${expense.id}/payment`,
        postJson({ payment_reference: paymentReference }),
      );
      setFeedback(`Manual payment recorded for expense #${expense.id}. No transfer was initiated.`);
      await loadData();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Unable to record the expense payment.');
    } finally {
      setWorking(null);
    }
  }

  async function prepareRemittance(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setWorking('remittance-create');
    setError(null);
    setFeedback(null);
    try {
      await request('/api/landlord/remittances', postJson({
        landlord_id: Number(data.get('landlord_id')),
        period_start: String(data.get('period_start') || ''),
        period_end: String(data.get('period_end') || ''),
      }));
      setFeedback('Remittance prepared and sent for manager approval.');
      event.currentTarget.reset();
      await loadData();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Unable to prepare the remittance.');
    } finally {
      setWorking(null);
    }
  }

  async function recordRemittancePayout(event: FormEvent<HTMLFormElement>, remittance: Remittance) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setWorking(`remittance-${remittance.id}`);
    setError(null);
    try {
      await request(
        `/api/landlord/remittances/${remittance.id}/payout`,
        postJson({
          payout_reference: String(data.get('payout_reference') || '').trim(),
          payout_date: String(data.get('payout_date') || ''),
        }),
      );
      setFeedback(`Manual payout evidence recorded for remittance #${remittance.id}. No transfer was initiated.`);
      await loadData();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Unable to record the payout.');
    } finally {
      setWorking(null);
    }
  }

  const outstandingTotal = payments.reduce(
    (total, payment) => total + Number(payment.amount) - Number(payment.allocated_amount),
    0,
  );
  const expensesAwaitingReview = expenses.filter((item) => item.status === 'submitted').length;
  const remittancesAwaitingReview = remittances.filter((item) => item.status === 'awaiting_approval').length;
  const cutoffTimestamp = nextAccountingCutoff();
  const cutoffHoursRemaining = Math.max(
    0,
    Math.ceil((cutoffTimestamp - Date.now()) / (60 * 60 * 1000)),
  );
  const cutoffLabel = new Intl.DateTimeFormat('en-KE', {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: 'Africa/Nairobi',
  }).format(cutoffTimestamp);
  const unresolvedCutoffItems =
    Math.max(payments.length, statementReconciliation?.row_counts.review || 0) +
    expensesAwaitingReview;
  const branchOptions = Array.from(
    new Map(
      landlords
        .filter((landlord) => landlord.branch_id && landlord.branch__name)
        .map((landlord) => [landlord.branch_id!, landlord.branch__name!]),
    ),
    ([id, name]) => ({ id, name }),
  ).sort((left, right) => left.name.localeCompare(right.name));
  const filteredRemittances = remittances.filter(
    (remittance) =>
      remittance.period_start.startsWith(remittanceMonth) &&
      (remittanceBranch === 'all' || String(remittance.branch_id) === remittanceBranch) &&
      (!remittanceLandlord || String(remittance.landlord.id) === remittanceLandlord) &&
      (!remittanceStatus || remittance.status === remittanceStatus) &&
      (!remittanceMinNet || Number(remittance.summary.net_payout || 0) >= Number(remittanceMinNet)) &&
      (!remittanceMaxNet || Number(remittance.summary.net_payout || 0) <= Number(remittanceMaxNet)) &&
      (!remittanceSearch.trim() || [
        remittance.landlord.name,
        remittance.branch_name,
        remittance.status,
        remittance.payout_reference || '',
        String(remittance.id),
      ].some((value) => value.toLocaleLowerCase().includes(remittanceSearch.trim().toLocaleLowerCase()))),
  );
  const filteredExpenses = expenses.filter((expense) => {
    const propertyName = properties.find((item) => item.id === expense.property_id)?.name || '';
    const search = expenseSearch.trim().toLocaleLowerCase();
    return (
      (!search || `${expense.description} ${expense.category} ${propertyName} ${expense.payment_reference || ''}`.toLocaleLowerCase().includes(search)) &&
      (!expenseProperty || String(expense.property_id) === expenseProperty) &&
      (!expenseCategory || expense.category === expenseCategory) &&
      (!expenseStatus || expense.status === expenseStatus) &&
      (!expenseFrom || expense.effective_from >= expenseFrom) &&
      (!expenseTo || expense.effective_from <= expenseTo) &&
      (!expenseMinAmount || Number(expense.amount) >= Number(expenseMinAmount)) &&
      (!expenseMaxAmount || Number(expense.amount) <= Number(expenseMaxAmount))
    );
  });
  const ledgerRows: FilterableLedgerRow[] = !operationalLedger
    ? []
    : ledgerType === 'monthly'
      ? operationalLedger.invoice_records ?? []
      : ledgerType === 'move-in'
       ? operationalLedger.ledger.filter(
         (entry): entry is MoveInLedgerRow => 'invoice_number' in entry,
       )
       : operationalLedger.ledger.filter(
         (entry): entry is MoveOutLedgerRow => 'number' in entry,
       );
  const ledgerStatuses = Array.from(new Set(ledgerRows.map((row) =>
    'payment_status' in row ? row.payment_status : row.status,
  ))).sort();
  const ledgerProperties = Array.from(
    new Map(ledgerRows.map((row) => [row.property_id, row.property_name])),
    ([id, name]) => ({ id, name }),
  ).sort((left, right) => left.name.localeCompare(right.name));
  const filteredLedgerRows = ledgerRows.filter((row) => {
    const invoiceNumber = 'invoice_number' in row ? row.invoice_number : row.number;
    const status = 'payment_status' in row ? row.payment_status : row.status;
    const amount = 'total' in row
      ? Number(row.total)
      : 'rent_and_utilities' in row
        ? Number(row.rent_and_utilities) + Number(row.security_deposit) + Number(row.utility_deposits)
        : Number(row.refund_amount);
    const search = ledgerSearch.trim().toLocaleLowerCase();
    return (
      (!search || `${invoiceNumber} ${row.tenant_name} ${row.property_name} ${row.unit_code}`.toLocaleLowerCase().includes(search)) &&
      (!ledgerProperty || String(row.property_id) === ledgerProperty) &&
      (!ledgerStatus || status === ledgerStatus) &&
      (!ledgerMinAmount || amount >= Number(ledgerMinAmount)) &&
      (!ledgerMaxAmount || amount <= Number(ledgerMaxAmount))
    );
  });
  const remittanceTotals = filteredRemittances.reduce(
    (totals, remittance) => {
      const summary = remittance.summary || {};
      totals.collections += Number(
        summary.collected_invoice_allocations || summary.billed_rent || 0,
      );
      totals.commission += Number(summary.commission || 0);
      totals.expenses += Number(summary.expenses || 0) + Number(summary.maintenance_costs || 0);
      totals.tax += Number(summary.tax || 0);
      totals.vat += Number(summary.vat || 0);
      totals.net += Number(summary.net_payout || 0);
      return totals;
    },
    { collections: 0, commission: 0, expenses: 0, tax: 0, vat: 0, net: 0 },
  );

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-[#f5f6f4] text-[#172820]">
      <header className="z-30 flex min-h-[76px] shrink-0 flex-wrap items-center justify-between gap-3 border-b border-[#e6e9e5] bg-white/95 px-4 py-3 shadow-[0_3px_16px_rgba(20,40,31,0.04)] backdrop-blur sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-4">
          <PortalNavigationToggle label="accountant navigation" />
          <AgencyBrand href="/accountant/reconciliation" size="small" compact />
          <span className="hidden text-xs font-semibold text-[#607268] xl:block">Accountant workspace</span>
          <span className="hidden h-8 w-px bg-slate-200 lg:block" />
          <span className="hidden items-center gap-2 rounded-full bg-[#f3f6f2] px-3 py-1.5 text-xs font-semibold text-[#466253] lg:inline-flex">
            <ShieldCheck size={14} className="text-[#668a4c]" /> Finance authorization required
          </span>
        </div>
        <SignOutButton />
      </header>

      <div className="flex min-h-0 flex-1 flex-col overflow-hidden md:flex-row">
        <ResponsivePortalSidebar label="Accountant navigation" desktopWidthClass="md:w-[260px]" className="border-r border-[#e6e9e5] bg-white px-4 py-7">
          <div className="mb-5 shrink-0 px-3">
            <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-[#91a095]">Workspace</p>
            <p className="mt-1 truncate text-xs text-[#8a978e]">Accounting & financial control</p>
          </div>
          <nav className="flex-1 space-y-1.5 overflow-y-auto" aria-label="Accountant sections">
            {ACCOUNTANT_NAV.map(({ id, label, href, icon: Icon }) => {
              const active = activeTab === id;
              return (
                <Link
                  key={id}
                  href={href}
                  aria-current={active ? 'page' : undefined}
                  className={`group flex items-center gap-3 rounded-xl border px-3 py-3 text-[13px] transition ${active ? 'border-[#e1ebd8] bg-[#f1f6ed] font-bold text-[#234630] shadow-[0_2px_8px_rgba(30,60,40,0.04)]' : 'border-transparent font-medium text-[#68776d] hover:bg-[#f7f9f6] hover:text-[#234630]'}`}
                >
                  <Icon size={17} strokeWidth={active ? 2.2 : 1.8} className={active ? 'text-[#668a4c]' : 'text-[#91a095] transition group-hover:text-[#668a4c]'} />
                  <span className="flex-1">{label}</span>
                  {active && <span className="h-1.5 w-1.5 rounded-full bg-[#83a95d]" />}
                </Link>
              );
            })}
          </nav>
          <div className="mt-auto shrink-0 pt-4">
            <div className="rounded-2xl border border-[#e7ece5] bg-[#f8faf7] p-4">
              <span className="grid h-8 w-8 place-items-center rounded-xl bg-white text-[#638256] shadow-sm"><ShieldCheck size={15} /></span>
              <p className="mt-3 text-xs font-bold text-[#314b39]">Finance access controls</p>
              <p className="mt-1 text-[11px] leading-relaxed text-[#839087]">Sensitive finance workflows require authorization and preserve approval separation.</p>
            </div>
          </div>
        </ResponsivePortalSidebar>
        <div className="min-h-0 min-w-0 flex-1 overflow-y-auto">
          <div className="mx-auto max-w-[1440px] px-4 pt-5 sm:px-6 lg:px-8">
            <PortalSectionBanner {...ACCOUNTANT_SECTION_COPY[activeTab]} />
          </div>
          <main className="mx-auto max-w-[1440px] space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        {feedback && (
          <div role="status" className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm font-medium text-emerald-900">
            <CheckCircle2 size={17} /> {feedback}
          </div>
        )}
        {(error || loadError) && (
          <div role="alert" className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-900">
            <CircleAlert className="mt-0.5 shrink-0" size={17} />
            <div className="flex-1">{error || loadError}</div>
            {loadError && <button className="font-bold underline" onClick={() => void loadData()}>Retry</button>}
          </div>
        )}

        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <SummaryCard label="Unmatched payments" value={String(payments.length)} hint={`${money.format(outstandingTotal)} awaiting allocation`} icon={<ArrowDownToLine size={18} />} />
          <SummaryCard label="Expenses for review" value={String(expensesAwaitingReview)} hint="Receipt evidence and approvals" icon={<Receipt size={18} />} />
          <SummaryCard label="Remittances awaiting approval" value={String(remittancesAwaitingReview)} hint="Manager decision required" icon={<Building2 size={18} />} />
          <SummaryCard label="Reconciled receipts" value={money.format(Number(reconciliation?.totals.matched || 0))} hint={`${reconciliation?.from || today()} to ${reconciliation?.to || today()}`} icon={<FileSpreadsheet size={18} />} />
        </section>

        <button onClick={() => void loadData()} disabled={loading} className="ml-auto inline-flex items-center gap-1.5 rounded-xl border border-[#dfe5df] bg-white px-3 py-2 text-xs font-semibold text-[#385343] hover:bg-[#f5f8f3] disabled:opacity-50" aria-label="Refresh workflows">
          <RefreshCw size={15} className={loading ? 'animate-spin' : ''} /> Refresh data
        </button>

        {loading && <div className="flex items-center gap-2 py-4 text-sm text-slate-500"><LoaderCircle size={17} className="animate-spin" /> Loading financial records…</div>}

        {!loading && activeTab === 'reconciliation' && (
          <nav className="flex flex-wrap gap-2 rounded-2xl border border-[#e7ece5] bg-white p-3" aria-label="Collections and reconciliation workflows">
            {([
              ['ledger', 'Three-ledger explorer'],
              ['payments', 'Unmatched M-Pesa queue'],
              ['bank', 'Bank import & inter-pot sweeps'],
              ['cash', 'Manual cash & cheque close'],
            ] as const).map(([panel, label]) => (
              <button
                key={panel}
                type="button"
                aria-pressed={reconciliationPanel === panel}
                onClick={() => setReconciliationPanel(panel)}
                className={`rounded-xl px-3 py-2 text-xs font-semibold transition ${reconciliationPanel === panel ? 'bg-[#173b2e] text-white shadow-sm' : 'bg-[#f5f8f3] text-[#45604f] hover:bg-[#eaf1e4]'}`}
              >
                {label}
              </button>
            ))}
          </nav>
        )}

        {!loading && activeTab === 'reconciliation' && reconciliationPanel === 'payments' && (
          <section className="space-y-4">
            <div>
              <h2 className="text-lg font-bold">Unmatched payments</h2>
              <p className="mt-1 text-sm text-slate-600">Confirm the outstanding invoice and amount before allocating a payment. Allocation records accounting only; it does not initiate a payment.</p>
            </div>
            {payments.length === 0 ? <EmptyState>No unmatched payments are available in your branch scope.</EmptyState> : payments.map((payment) => (
              <article key={payment.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <strong className="font-mono text-sm">{payment.reference}</strong>
                      <span className="rounded-full bg-amber-50 px-2.5 py-1 text-xs font-bold text-amber-800">{payment.status.replaceAll('_', ' ')}</span>
                      <span className="font-bold">{money.format(Number(payment.amount))}</span>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">Received {new Date(payment.received_at).toLocaleString()} · Phone {payment.payer_phone || '—'} · Account reference {payment.account_reference || '—'}</p>
                    {payment.suggestions.length > 0 && <p className="mt-2 text-xs text-emerald-800">Possible tenant: {payment.suggestions.map((item) => item.tenant).join(', ')}</p>}
                  </div>
                  {candidates[payment.id] === undefined && (
                    <button className={secondaryButtonClass} disabled={loadingCandidates === payment.id} onClick={() => void loadCandidates(payment.id)}>
                      {loadingCandidates === payment.id && <LoaderCircle size={15} className="animate-spin" />} Find outstanding invoices
                    </button>
                  )}
                </div>
                {candidates[payment.id] && (
                  <AllocationForm
                    id={payment.id}
                    candidates={candidates[payment.id]}
                    selected={selectedInvoices[payment.id] || ''}
                    amount={allocationAmounts[payment.id] || ''}
                    busy={working === `payment-${payment.id}`}
                    onSelect={(value) => setSelectedInvoices((current) => ({ ...current, [payment.id]: value }))}
                    onAmount={(value) => setAllocationAmounts((current) => ({ ...current, [payment.id]: value }))}
                    onSubmit={() => void allocatePayment(payment.id)}
                  />
                )}
              </article>
            ))}
          </section>
        )}

        {!loading && activeTab === 'reconciliation' && reconciliationPanel !== 'payments' && (
          <>
          <section className="space-y-5">
            {reconciliationPanel === 'ledger' && <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
              <div className="flex flex-wrap items-end justify-between gap-3 border-b border-slate-200 p-4">
                <div>
                  <h2 className="font-bold">Operational ledgers</h2>
                  <p className="mt-1 text-xs text-slate-500">Review monthly rent, move-in trust deposits, and move-out deposit refunds.</p>
                </div>
                <Field label="Ledger month">
                  <input
                    className={inputClass}
                    type="month"
                    value={ledgerMonth}
                    onChange={(event) => setLedgerMonth(event.target.value)}
                  />
                </Field>
              </div>
              <div className="flex flex-wrap gap-2 border-b border-slate-100 p-3">
                {([
                  ['monthly', 'Monthly rent'],
                  ['move-in', 'Move-in'],
                  ['move-out', 'Move-out'],
                ] as const).map(([type, label]) => (
                  <button
                    key={type}
                    type="button"
                    className={ledgerType === type ? buttonClass : secondaryButtonClass}
                    onClick={() => {
                      setLedgerType(type);
                      setLedgerSearch('');
                      setLedgerProperty('');
                      setLedgerStatus('');
                      setLedgerMinAmount('');
                      setLedgerMaxAmount('');
                    }}
                  >
                    {label} ledger
                  </button>
                ))}
              </div>
              <div className="grid gap-3 border-b border-slate-100 p-4 sm:grid-cols-2 lg:grid-cols-5">
                <Field label="Search invoice, tenant, property, or unit">
                  <input className={inputClass} value={ledgerSearch} onChange={(event) => setLedgerSearch(event.target.value)} />
                </Field>
                <Field label="Property">
                  <select className={inputClass} value={ledgerProperty} onChange={(event) => setLedgerProperty(event.target.value)}>
                    <option value="">All properties</option>
                    {ledgerProperties.map((property) => <option key={property.id} value={property.id}>{property.name}</option>)}
                  </select>
                </Field>
                <Field label="Status">
                  <select className={inputClass} value={ledgerStatus} onChange={(event) => setLedgerStatus(event.target.value)}>
                    <option value="">All statuses</option>
                    {ledgerStatuses.map((status) => <option key={status} value={status}>{status.replaceAll('_', ' ')}</option>)}
                  </select>
                </Field>
                <Field label="Minimum amount">
                  <input className={inputClass} type="number" min="0" step="0.01" value={ledgerMinAmount} onChange={(event) => setLedgerMinAmount(event.target.value)} />
                </Field>
                <Field label="Maximum amount">
                  <input className={inputClass} type="number" min="0" step="0.01" value={ledgerMaxAmount} onChange={(event) => setLedgerMaxAmount(event.target.value)} />
                </Field>
              </div>
              {ledgerLoading ? (
                <div className="flex items-center gap-2 p-5 text-sm text-slate-500"><LoaderCircle size={16} className="animate-spin" /> Loading ledger…</div>
              ) : ledgerError ? (
                <div role="alert" className="p-5 text-sm text-red-800">{ledgerError}</div>
              ) : operationalLedger ? (
                <>
                  <div className="grid gap-2 border-b border-slate-100 p-4 sm:grid-cols-2 lg:grid-cols-4">
                    {Object.entries(operationalLedger.summary).map(([label, value]) => {
                      const countLabels: Record<string, string> = {
                        records: 'Records',
                        cleared: 'Cleared records',
                        partial: 'Partially paid records',
                        unpaid: 'Unpaid records',
                      };
                      const countLabel = countLabels[label];
                      const numeric = Number(value);
                      const formatted = countLabel === undefined && Number.isFinite(numeric)
                        ? money.format(numeric)
                        : String(value);
                      return (
                        <div key={label} className="rounded-lg bg-slate-50 p-3">
                          <span className="block text-xs text-slate-500">
                            {countLabel || label.replaceAll('_', ' ')}
                          </span>
                          <strong>{formatted}</strong>
                        </div>
                      );
                    })}
                  </div>
                  {ledgerRows.length === 0 ? (
                    <EmptyState>No invoice records are available for this ledger month.</EmptyState>
                  ) : filteredLedgerRows.length === 0 ? (
                    <EmptyState>No invoice records match these filters.</EmptyState>
                  ) : (
                    <div className="overflow-x-auto">
                      <p className="px-4 py-2 text-xs text-slate-500">Showing {filteredLedgerRows.length} of {ledgerRows.length} records for {operationalLedger.month}.</p>
                      {ledgerType === 'monthly' && (
                        <table className="w-full min-w-[1050px] text-left text-sm">
                          <thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-3 py-2">Invoice</th><th className="px-3 py-2">Tenant</th><th className="px-3 py-2">Property / unit</th><th className="px-3 py-2">Period / due</th><th className="px-3 py-2">Invoiced</th><th className="px-3 py-2">Paid</th><th className="px-3 py-2">Waived</th><th className="px-3 py-2">Balance</th><th className="px-3 py-2">Status</th></tr></thead>
                          <tbody className="divide-y divide-slate-100">
                            {filteredLedgerRows.map((entry) => {
                              if (!('total' in entry)) return null;
                              return <tr key={entry.id}><td className="px-3 py-3 font-mono font-semibold">{entry.invoice_number}</td><td className="px-3 py-3">{entry.tenant_name}</td><td className="px-3 py-3">{entry.property_name}<p className="text-xs text-slate-500">{entry.unit_code} · {entry.branch_name}</p></td><td className="px-3 py-3">{entry.period_start}<p className="text-xs text-slate-500">Due {entry.due_date}</p></td><td className="px-3 py-3">{money.format(Number(entry.total))}</td><td className="px-3 py-3">{money.format(Number(entry.paid))}</td><td className="px-3 py-3">{money.format(Number(entry.waived))}</td><td className="px-3 py-3 font-semibold">{money.format(Number(entry.balance))}</td><td className="px-3 py-3"><StatusBadge status={entry.status} /></td></tr>;
                            })}
                          </tbody>
                        </table>
                      )}
                      {ledgerType === 'move-in' && (
                        <table className="w-full min-w-[1150px] text-left text-sm">
                          <thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-3 py-2">Invoice</th><th className="px-3 py-2">Tenant</th><th className="px-3 py-2">Property / unit</th><th className="px-3 py-2">Rent & utilities</th><th className="px-3 py-2">Security deposit</th><th className="px-3 py-2">Utility deposits</th><th className="px-3 py-2">Paid</th><th className="px-3 py-2">Balance</th><th className="px-3 py-2">Status</th></tr></thead>
                          <tbody className="divide-y divide-slate-100">
                            {filteredLedgerRows.map((entry) => {
                              if (!('payment_status' in entry)) return null;
                              return <tr key={entry.id}><td className="px-3 py-3 font-mono font-semibold">{entry.invoice_number}<p className="text-xs font-sans text-slate-500">{entry.period_start}</p></td><td className="px-3 py-3">{entry.tenant_name}</td><td className="px-3 py-3">{entry.property_name}<p className="text-xs text-slate-500">{entry.unit_code}</p></td><td className="px-3 py-3">{money.format(Number(entry.rent_and_utilities))}</td><td className="px-3 py-3">{money.format(Number(entry.security_deposit))}</td><td className="px-3 py-3">{money.format(Number(entry.utility_deposits))}</td><td className="px-3 py-3">{money.format(Number(entry.paid))}</td><td className="px-3 py-3 font-semibold">{money.format(Number(entry.balance))}</td><td className="px-3 py-3"><StatusBadge status={entry.payment_status} />{entry.payments.map((payment) => <a key={`${entry.id}-${payment.id}`} className="mt-1 block text-xs text-emerald-800 underline" href={`/api/accountant/workflows/payments/${payment.id}/receipt`}>Receipt {payment.reference}</a>)}</td></tr>;
                            })}
                          </tbody>
                        </table>
                      )}
                      {ledgerType === 'move-out' && (
                        <table className="w-full min-w-[1000px] text-left text-sm">
                          <thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-3 py-2">Refund invoice</th><th className="px-3 py-2">Tenant</th><th className="px-3 py-2">Property / unit</th><th className="px-3 py-2">Issued</th><th className="px-3 py-2">Refund</th><th className="px-3 py-2">Deposit deduction</th><th className="px-3 py-2">Payout</th><th className="px-3 py-2">Status</th></tr></thead>
                          <tbody className="divide-y divide-slate-100">
                            {filteredLedgerRows.map((entry) => {
                              if (!('refund_amount' in entry)) return null;
                              return <tr key={entry.id}><td className="px-3 py-3 font-mono font-semibold">{entry.number}</td><td className="px-3 py-3">{entry.tenant_name}</td><td className="px-3 py-3">{entry.property_name}<p className="text-xs text-slate-500">{entry.unit_code}</p></td><td className="px-3 py-3">{entry.issued_at.slice(0, 10)}</td><td className="px-3 py-3 font-semibold">{money.format(Number(entry.refund_amount))}</td><td className="px-3 py-3">{money.format(Number(entry.deduction_from_deposit))}</td><td className="px-3 py-3">{entry.payout_reference || 'Not recorded'}<p className="text-xs text-slate-500">{entry.payout_date || ''}</p></td><td className="px-3 py-3"><StatusBadge status={entry.status} /></td></tr>;
                            })}
                          </tbody>
                        </table>
                      )}
                    </div>
                  )}
                </>
              ) : null}
            </div>}

            {reconciliationPanel === 'bank' && <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
              <form onSubmit={importStatement} className="rounded-xl border border-slate-200 bg-white p-5">
                <h2 className="font-bold">Import bank statement</h2>
                <p className="mb-4 mt-1 text-xs text-slate-500">CSV or MT940 bank statement. Duplicate references and invalid rows are flagged for review.</p>
                <Field label="Statement file">
                  <input className={inputClass} name="file" type="file" accept=".csv,.mt940,.sta,.940,.txt" required />
                </Field>
                <button className={`${buttonClass} mt-4`} disabled={working === 'statement-import'}>
                  {working === 'statement-import' ? <LoaderCircle size={16} className="animate-spin" /> : <Upload size={16} />} Import statement
                </button>
              </form>

              <form onSubmit={(event) => void refreshReconciliation(event)} className="rounded-xl border border-slate-200 bg-white p-5">
                <h2 className="font-bold">Daily reconciliation</h2>
                <p className="mb-4 mt-1 text-xs text-slate-500">Compare received, matched, unmatched, and reversed amounts for a selected period.</p>
                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label="From"><input className={inputClass} type="date" value={reportFrom} onChange={(event) => setReportFrom(event.target.value)} required /></Field>
                  <Field label="To"><input className={inputClass} type="date" value={reportTo} onChange={(event) => setReportTo(event.target.value)} required /></Field>
                </div>
                <button className={`${secondaryButtonClass} mt-4`}>Refresh totals</button>
                <div className="mt-4 grid grid-cols-2 gap-2 text-sm sm:grid-cols-3">
                  {Object.entries(reconciliation?.totals || {}).map(([name, value]) => (
                    <div key={name} className="rounded-lg bg-slate-50 p-3">
                      <span className="block text-xs capitalize text-slate-500">{name}</span><strong>{money.format(Number(value))}</strong>
                    </div>
                  ))}
                </div>
              </form>
            </div>}

            {reconciliationPanel === 'bank' && statement && (
              <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 p-4">
                  <div><h3 className="font-bold">{statement.filename}</h3><p className="text-xs text-slate-500">{statement.valid_rows} valid · {statement.invalid_rows} invalid · {statement.total_rows} total rows</p></div>
                  <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold">Statement #{statement.id}</span>
                </div>
                <div className="grid gap-2 border-b border-slate-100 p-4 text-sm sm:grid-cols-3">
                  <Amount label="Statement amount" value={statementReconciliation?.totals.statement_amount} />
                  <Amount label="Valid amount" value={statementReconciliation?.totals.valid_amount} />
                  <Amount label="Matched amount" value={statementReconciliation?.totals.matched_amount} />
                </div>
                <div className="divide-y divide-slate-100">
                  {statement.rows.map((row) => (
                    <div key={row.id} className="grid gap-3 p-4 lg:grid-cols-[1fr_auto]">
                      <div>
                        <div className="flex flex-wrap items-center gap-2 text-sm">
                          <strong>Row {row.row_number}</strong><span className="font-mono">{row.reference}</span>
                          <span>{row.amount ? money.format(Number(row.amount)) : 'No valid amount'}</span>
                          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs">{row.status}</span>
                        </div>
                        <p className="mt-1 text-xs text-slate-500">{row.transaction_date || 'Date missing'} · {row.account_reference || 'No account ref'} · {row.payer_phone || 'No phone'}</p>
                        {row.validation_error && <p className="mt-1 text-xs font-semibold text-red-700">{row.validation_error}</p>}
                      </div>
                      {row.status === 'review' && row.payment_id && (
                        <div className="flex flex-wrap items-end gap-2">
                          {candidates[row.payment_id] === undefined ? (
                            <button className={secondaryButtonClass} onClick={() => void loadCandidates(row.payment_id!)}>Load invoices</button>
                          ) : (
                            <AllocationForm
                              id={row.payment_id}
                              candidates={candidates[row.payment_id]}
                              selected={selectedInvoices[row.payment_id] || ''}
                              amount={allocationAmounts[row.payment_id] || row.amount || ''}
                              busy={working === `payment-${row.payment_id}`}
                              compact
                              onSelect={(value) => setSelectedInvoices((current) => ({ ...current, [row.payment_id!]: value }))}
                              onAmount={(value) => setAllocationAmounts((current) => ({ ...current, [row.payment_id!]: value }))}
                              onSubmit={() => void matchStatementRow(row)}
                            />
                          )}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </section>
          {reconciliationPanel === 'bank' && <AccountantFinancePanel section="treasury" treasuryView="sweeps" />}
          {reconciliationPanel === 'cash' && <AccountantFinancePanel section="treasury" treasuryView="cash-close" />}
          </>
        )}

        {!loading && activeTab === 'expenses' && (
          <>
          <section className="space-y-5">
            <div>
              <h2 className="text-lg font-bold">Property expenses</h2>
              <p className="mt-1 text-sm text-slate-600">Attach receipt evidence, preserve approval separation, and record completed payments using their references. No payments are sent from this portal.</p>
            </div>
            <form onSubmit={createExpense} className="grid gap-3 rounded-xl border border-slate-200 bg-white p-5 sm:grid-cols-2 lg:grid-cols-3">
              <Field label="Property">
                <select className={inputClass} name="property_id" required defaultValue="">
                  <option value="" disabled>Select property</option>
                  {properties.map((property) => <option key={property.id} value={property.id}>{property.name}</option>)}
                </select>
              </Field>
              <Field label="Category"><input className={inputClass} name="category" required maxLength={100} placeholder="Repairs, rates, insurance…" /></Field>
              <Field label="Amount (KES)"><input className={inputClass} name="amount" type="number" min="0.01" step="0.01" required /></Field>
              <Field label="Description"><input className={inputClass} name="description" required maxLength={255} /></Field>
              <Field label="Effective date"><input className={inputClass} name="effective_from" type="date" required defaultValue={today()} /></Field>
              <Field label="Accounting period">
                <input className={inputClass} name="expense_period" type="month" defaultValue={today().slice(0, 7)} required />
              </Field>
              <Field label="Recurrence">
                <select className={inputClass} name="recurrence" defaultValue="one_off">
                  <option value="one_off">One-off</option><option value="monthly">Monthly</option><option value="quarterly">Quarterly</option><option value="annual">Annual</option>
                </select>
              </Field>
              <Field label="Receipt evidence (PDF or image)">
                <input className={inputClass} name="receipt" type="file" accept=".pdf,.png,.jpg,.jpeg,.webp" />
              </Field>
              <div className="flex items-end"><button className={buttonClass} disabled={working === 'expense-create'}>{working === 'expense-create' ? <LoaderCircle size={16} className="animate-spin" /> : <Receipt size={16} />} Submit expense</button></div>
            </form>

            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
              <div className="border-b border-slate-200 p-4">
                <h3 className="font-bold">Expense register</h3>
                <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <Field label="Search description/category/reference">
                    <input className={inputClass} value={expenseSearch} onChange={(event) => setExpenseSearch(event.target.value)} />
                  </Field>
                  <Field label="Property">
                    <select className={inputClass} value={expenseProperty} onChange={(event) => setExpenseProperty(event.target.value)}>
                      <option value="">All properties</option>
                      {properties.map((property) => <option key={property.id} value={property.id}>{property.name}</option>)}
                    </select>
                  </Field>
                  <Field label="Category">
                    <select className={inputClass} value={expenseCategory} onChange={(event) => setExpenseCategory(event.target.value)}>
                      <option value="">All categories</option>
                      {Array.from(new Set(expenses.map((expense) => expense.category))).sort().map((category) => <option key={category} value={category}>{category.replaceAll('_', ' ')}</option>)}
                    </select>
                  </Field>
                  <Field label="Status">
                    <select className={inputClass} value={expenseStatus} onChange={(event) => setExpenseStatus(event.target.value)}>
                      <option value="">All statuses</option>
                      {Array.from(new Set(expenses.map((expense) => expense.status))).sort().map((status) => <option key={status} value={status}>{status.replaceAll('_', ' ')}</option>)}
                    </select>
                  </Field>
                  <Field label="Effective from"><input className={inputClass} type="date" value={expenseFrom} onChange={(event) => setExpenseFrom(event.target.value)} /></Field>
                  <Field label="Effective to"><input className={inputClass} type="date" value={expenseTo} onChange={(event) => setExpenseTo(event.target.value)} /></Field>
                  <Field label="Minimum amount"><input className={inputClass} type="number" min="0" step="0.01" value={expenseMinAmount} onChange={(event) => setExpenseMinAmount(event.target.value)} /></Field>
                  <Field label="Maximum amount"><input className={inputClass} type="number" min="0" step="0.01" value={expenseMaxAmount} onChange={(event) => setExpenseMaxAmount(event.target.value)} /></Field>
                </div>
              </div>
              {expenses.length === 0 ? <EmptyState>No expenses are available in your branch scope.</EmptyState> : filteredExpenses.length === 0 ? <EmptyState>No expenses match these filters.</EmptyState> : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[1100px] text-left text-sm">
                    <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                      <tr><th className="px-3 py-2">Expense</th><th className="px-3 py-2">Property</th><th className="px-3 py-2">Category</th><th className="px-3 py-2">Effective date</th><th className="px-3 py-2">Accounting period</th><th className="px-3 py-2">Amount</th><th className="px-3 py-2">Status / receipt</th><th className="px-3 py-2">Actions</th></tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {filteredExpenses.map((expense) => {
                        const propertyName = properties.find((item) => item.id === expense.property_id)?.name || `Property #${expense.property_id}`;
                        return (
                          <tr key={expense.id}>
                            <td className="px-3 py-3"><strong>{expense.description}</strong><p className="text-xs text-slate-500">#{expense.id}{expense.payment_reference ? ` · ${expense.payment_reference}` : ''}{expense.rejection_reason ? ` · Rejected: ${expense.rejection_reason}` : ''}</p></td>
                            <td className="px-3 py-3">{propertyName}</td>
                            <td className="px-3 py-3">{expense.category}</td>
                            <td className="px-3 py-3">{expense.effective_from}</td>
                            <td className="px-3 py-3">{expense.expense_period?.slice(0, 7) || expense.effective_from.slice(0, 7)}</td>
                            <td className="px-3 py-3 font-semibold">{money.format(Number(expense.amount))}</td>
                            <td className="px-3 py-3"><StatusBadge status={expense.status} /><p className="mt-1 text-xs text-slate-500">{expense.receipt_available ? 'Receipt attached' : 'Receipt missing'}{expense.requires_landlord_approval && expense.status === 'submitted' ? ' · Landlord approval required' : ''}</p></td>
                            <td className="px-3 py-3">
                              <div className="flex min-w-[240px] flex-wrap items-end gap-2">
                                {expense.receipt_available && <a className={secondaryButtonClass} href={`/api/accountant/workflows/property-expenses/${expense.id}/receipt/view`} target="_blank" rel="noreferrer"><Receipt size={15} /> Receipt</a>}
                                {expense.status === 'submitted' && expense.receipt_available && expense.submitted_by !== currentUserId && <button className={secondaryButtonClass} disabled={working === `expense-${expense.id}`} onClick={() => void approveExpense(expense)}>Approve</button>}
                                {expense.status === 'approved' && <form onSubmit={(event) => void recordExpensePayment(event, expense)} className="flex items-end gap-2"><Field label="Payment reference"><input className={`${inputClass} min-w-40`} name="payment_reference" required maxLength={100} /></Field><button className={buttonClass} disabled={working === `expense-${expense.id}`}>Record payment</button></form>}
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </section>
          <AccountantFinancePanel section="deposits" />
          </>
        )}

        {!loading && activeTab === 'remittances' && (
          <section className="space-y-5">
            <div className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border p-4 ${unresolvedCutoffItems ? 'border-amber-200 bg-amber-50 text-amber-950' : 'border-emerald-200 bg-emerald-50 text-emerald-950'}`}>
              <div>
                <h2 className="font-bold">{unresolvedCutoffItems ? `${unresolvedCutoffItems} item(s) need review before close` : 'Remittance readiness checks are clear'}</h2>
                <p className="mt-1 text-xs">Next remittance calculation: {cutoffLabel} EAT · 10th at 00:05 · {cutoffHoursRemaining} hour(s) remaining</p>
              </div>
              {unresolvedCutoffItems ? <CircleAlert size={20} /> : <CheckCircle2 size={20} />}
            </div>
            <div>
              <h2 className="text-lg font-bold">Landlord remittances</h2>
              <p className="mt-1 text-sm text-slate-600">Prepare a period statement for manager approval. Once approved, record the payout made outside the platform with its reference and date. No transfer is initiated here.</p>
            </div>
            <form onSubmit={prepareRemittance} className="grid gap-3 rounded-xl border border-slate-200 bg-white p-5 sm:grid-cols-2 lg:grid-cols-4">
              <Field label="Landlord">
                <select name="landlord_id" className={inputClass} required defaultValue="">
                  <option value="" disabled>Select landlord</option>
                  {landlords.map((landlord) => <option key={landlord.id} value={landlord.id}>{landlord.name}{landlord.branch__name ? ` · ${landlord.branch__name}` : ''}</option>)}
                </select>
              </Field>
              <Field label="Period start"><input className={inputClass} name="period_start" type="date" required defaultValue={firstOfMonth()} /></Field>
              <Field label="Period end"><input className={inputClass} name="period_end" type="date" required defaultValue={today()} /></Field>
              <div className="flex items-end"><button className={buttonClass} disabled={working === 'remittance-create'}>Prepare statement</button></div>
            </form>
            <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <Field label="Statement period">
                  <input className={inputClass} type="month" value={remittanceMonth} onChange={(event) => setRemittanceMonth(event.target.value)} />
                </Field>
                <Field label="Branch">
                  <select className={inputClass} value={remittanceBranch} onChange={(event) => setRemittanceBranch(event.target.value)}>
                    <option value="all">All accessible branches</option>
                    {branchOptions.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
                  </select>
                </Field>
                <Field label="Landlord">
                  <select className={inputClass} value={remittanceLandlord} onChange={(event) => setRemittanceLandlord(event.target.value)}>
                    <option value="">All landlords</option>
                    {landlords.map((landlord) => <option key={landlord.id} value={landlord.id}>{landlord.name}</option>)}
                  </select>
                </Field>
                <Field label="Remittance status">
                  <select className={inputClass} value={remittanceStatus} onChange={(event) => setRemittanceStatus(event.target.value)}>
                    <option value="">All statuses</option>
                    {Array.from(new Set(remittances.map((remittance) => remittance.status))).sort().map((status) => <option key={status} value={status}>{status.replaceAll('_', ' ')}</option>)}
                  </select>
                </Field>
                <Field label="Search landlord, branch, reference, or statement #">
                  <input className={inputClass} value={remittanceSearch} onChange={(event) => setRemittanceSearch(event.target.value)} />
                </Field>
                <Field label="Minimum net payout"><input className={inputClass} type="number" min="0" step="0.01" value={remittanceMinNet} onChange={(event) => setRemittanceMinNet(event.target.value)} /></Field>
                <Field label="Maximum net payout"><input className={inputClass} type="number" min="0" step="0.01" value={remittanceMaxNet} onChange={(event) => setRemittanceMaxNet(event.target.value)} /></Field>
              </div>
              {filteredRemittances.length > 0 && (
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  <Amount label="Collected" value={String(remittanceTotals.collections)} />
                  <Amount label="Commission" value={String(remittanceTotals.commission)} />
                  <Amount label="Expenses" value={String(remittanceTotals.expenses)} />
                  <Amount label="MRI withheld" value={String(remittanceTotals.tax)} />
                  <Amount label="VAT" value={String(remittanceTotals.vat)} />
                  <Amount label="Net payouts" value={String(remittanceTotals.net)} />
                </div>
              )}
            </section>
            {remittances.length === 0 ? <EmptyState>No remittance statements are available in your branch scope.</EmptyState> : filteredRemittances.length === 0 ? <EmptyState>No statements match the selected remittance filters.</EmptyState> : (
              <div className="space-y-3">
                {filteredRemittances.map((remittance) => (
                  <article key={remittance.id} className="rounded-xl border border-slate-200 bg-white p-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2"><h3 className="font-bold">{remittance.landlord.name}</h3><StatusBadge status={remittance.status} /></div>
                        <p className="mt-1 text-xs text-slate-500">{remittance.branch_name} · {remittance.period_start} to {remittance.period_end} · Statement #{remittance.id}</p>
                      </div>
                      <div className="text-right"><p className="text-xs text-slate-500">Net payout</p><strong className="text-lg">{money.format(Number(remittance.summary.net_payout || 0))}</strong></div>
                    </div>
                    <div className="mt-3 grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
                      <Amount label="Collections" value={remittance.summary.collected_invoice_allocations} />
                      <Amount label="Commission" value={remittance.summary.commission} />
                      <Amount label="Expenses" value={remittance.summary.expenses} />
                      <Amount label="Tax / MRI" value={remittance.summary.tax} />
                      <Amount label="VAT" value={remittance.summary.vat} />
                    </div>
                    {remittance.properties.length > 0 && (
                      <div className="mt-4 border-t border-slate-100 pt-4">
                        <h4 className="text-sm font-bold">Property breakdown</h4>
                        <div className="mt-2 space-y-2">
                          {remittance.properties.map((property) => {
                            const period = remittance.period_start.slice(0, 7);
                            const relatedExpenses = expenses.filter(
                              (expense) =>
                                expense.property_id === property.property_id &&
                                (expense.status === 'approved' || expense.status === 'paid') &&
                                (expense.expense_period || expense.effective_from).startsWith(period),
                            );
                            return (
                              <div key={property.property_id} className="rounded-lg bg-slate-50 p-3">
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <strong className="text-sm">{property.property_name || property.property}</strong>
                                  <span className="text-xs text-slate-600">Net {money.format(Number(property.net_payout || 0))}</span>
                                </div>
                                <p className="mt-1 text-xs text-slate-500">
                                  Collected {money.format(Number(property.base_rent_collected || property.collected_invoice_allocations || 0))}
                                  {' · '}Commission {money.format(Number(property.commission_amount || 0))}
                                  {' · '}Expenses {money.format(Number(property.expenses_amount || 0))}
                                  {' · '}MRI {money.format(Number(property.mri_withheld || property.mri_due || 0))}
                                  {' · '}VAT {money.format(Number(property.vat_amount || 0))}
                                </p>
                                {relatedExpenses.length > 0 && (
                                  <ul className="mt-2 space-y-1">
                                    {relatedExpenses.map((expense) => (
                                      <li key={expense.id} className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
                                        <span>{expense.description} · {money.format(Number(expense.amount))} · {expense.status}</span>
                                        {expense.receipt_available && (
                                          <a className="font-semibold text-emerald-800 underline" href={`/api/accountant/workflows/property-expenses/${expense.id}/receipt/view`} target="_blank" rel="noreferrer">View receipt</a>
                                        )}
                                      </li>
                                    ))}
                                  </ul>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}
                    {remittance.rejection_reason && <p className="mt-3 text-sm text-red-700">Manager note: {remittance.rejection_reason}</p>}
                    {remittance.status === 'awaiting_approval' && <p className="mt-3 text-xs font-semibold text-amber-800">Awaiting a manager’s independent review.</p>}
                    {remittance.status === 'approved' && (
                      <form onSubmit={(event) => void recordRemittancePayout(event, remittance)} className="mt-4 grid gap-3 border-t border-slate-100 pt-4 sm:grid-cols-3">
                        <Field label="Payout reference"><input className={inputClass} name="payout_reference" required maxLength={100} /></Field>
                        <Field label="Date paid"><input className={inputClass} name="payout_date" type="date" required defaultValue={today()} /></Field>
                        <div className="flex items-end"><button className={buttonClass} disabled={working === `remittance-${remittance.id}`}>Record manual payout</button></div>
                      </form>
                    )}
                    {remittance.payout_reference && <p className="mt-3 text-xs text-emerald-800">Recorded payout: {remittance.payout_reference} · {remittance.payout_date}</p>}
                  </article>
                ))}
              </div>
            )}
          </section>
        )}

        {!loading && activeTab === 'tax' && (
          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <TaxExportsPanel />
          </section>
        )}

        {!loading && activeTab === 'reports' && <AccountantFinancePanel section="reports" />}
          </main>
        </div>
      </div>
    </div>
  );
}

function SummaryCard({ label, value, hint, icon }: { label: string; value: string; hint: string; icon: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-center justify-between text-slate-500"><span className="text-xs font-bold uppercase tracking-wide">{label}</span>{icon}</div>
      <p className="mt-2 text-xl font-bold text-slate-900">{value}</p>
      <p className="mt-1 text-xs text-slate-500">{hint}</p>
    </div>
  );
}

function AllocationForm({
  id,
  candidates,
  selected,
  amount,
  busy,
  compact = false,
  onSelect,
  onAmount,
  onSubmit,
}: {
  id: number;
  candidates: InvoiceCandidate[];
  selected: string;
  amount: string;
  busy: boolean;
  compact?: boolean;
  onSelect: (value: string) => void;
  onAmount: (value: string) => void;
  onSubmit: () => void;
}) {
  return (
    <div className={`mt-4 grid gap-2 ${compact ? 'w-full sm:grid-cols-[minmax(0,1fr)_150px_auto]' : 'sm:grid-cols-[minmax(0,1fr)_180px_auto]'}`}>
      <Field label="Outstanding invoice">
        <select className={inputClass} value={selected} onChange={(event) => onSelect(event.target.value)} required>
          <option value="" disabled>{candidates.length ? 'Select invoice' : 'No outstanding invoices'}</option>
          {candidates.map((invoice) => <option key={`${id}-${invoice.id}`} value={invoice.id}>{invoice.number} · {invoice.tenant} · {invoice.property} · Due {money.format(Number(invoice.outstanding))}</option>)}
        </select>
      </Field>
      <Field label="Amount to allocate (KES)">
        <input className={inputClass} type="number" min="0.01" step="0.01" value={amount} onChange={(event) => onAmount(event.target.value)} required />
      </Field>
      <button
        type="button"
        className={`${buttonClass} self-end`}
        disabled={busy || candidates.length === 0 || !selected}
        onClick={onSubmit}
      >
        {busy ? <LoaderCircle size={15} className="animate-spin" /> : <CheckCircle2 size={15} />} Allocate
      </button>
      <span className="sr-only">Payment {id}</span>
    </div>
  );
}

function Amount({ label, value }: { label: string; value?: string }) {
  return <div className="rounded-lg bg-slate-50 p-3"><span className="block text-xs text-slate-500">{label}</span><strong>{value == null ? '—' : money.format(Number(value))}</strong></div>;
}

function StatusBadge({ status }: { status: string }) {
  const tone = status === 'approved' || status === 'paid' || status === 'no_payout'
    ? 'bg-emerald-50 text-emerald-800'
    : status === 'rejected'
      ? 'bg-red-50 text-red-800'
      : 'bg-amber-50 text-amber-800';
  return <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${tone}`}>{status.replaceAll('_', ' ')}</span>;
}

function EmptyState({ children }: { children: React.ReactNode }) {
  return <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">{children}</div>;
}
