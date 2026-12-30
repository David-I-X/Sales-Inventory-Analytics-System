export interface User {
  id: number;
  email: string;
  full_name: string;
  role: 'admin' | 'operator' | 'viewer' | 'accountant';
  tenant_id: number;
  tenant_name?: string;
  enabled_modules?: string[];
  is_active: boolean;
  created_at: string;
}

export interface CompanySignupPayload {
  company_name: string;
  business_profile: 'services' | 'complete';
  full_name: string;
  email: string;
  password: string;
}

export interface CompanySignupResponse extends TokenPair {
  tenant_id: number;
  tenant_name: string;
  user_email: string;
}

export type ModuleSettingValue = string | number | boolean;

export interface ModuleStatus {
  slug: string;
  name: string;
  description: string;
  category: string;
  icon: string;
  dependencies: string[];
  is_enabled: boolean;
  unmet_dependencies: string[];
  settings?: Record<string, ModuleSettingValue>;
}

export interface ModuleCatalogResponse {
  modules: ModuleStatus[];
  total_active: number;
  total_available: number;
}

export interface ModuleToggleResponse {
  slug: string;
  name: string;
  is_enabled: boolean;
  enabled_modules: string[];
  message: string;
}

export interface ModuleSettingsResponse {
  slug: string;
  name: string;
  settings: Record<string, ModuleSettingValue>;
  message: string;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface Contact {
  id: number;
  name: string;
  phone: string | null;
  email: string | null;
  whatsapp_id: string | null;
  funnel_stage: string;
  lead_score: number;
  metadata: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface Invoice {
  id: number;
  tenant_id: number;
  contact_id: number;
  invoice_number: string;
  cufe: string | null;
  dian_status: string;
  subtotal: number;
  tax: number;
  total: number;
  amount_paid?: number;
  balance_due?: number;
  payment_status?: 'pending' | 'partial' | 'paid' | 'overdue' | string;
  due_date?: string | null;
  line_items: LineItem[];
  dian_response: Record<string, unknown> | null;
  qr_url?: string | null;
  pdf_url?: string | null;
  issued_at: string;
  dian_responded_at: string | null;
}

export interface LineItem {
  description: string;
  quantity: number;
  unit_price: number;
}

export interface MlAlert {
  id: number;
  alert_type: string;
  message: string;
  data: Record<string, unknown>;
  is_read: boolean;
  generated_at: string;
}

export interface LeadScoreItem {
  contact_id: number;
  name: string;
  phone: string | null;
  funnel_stage: string;
  score: number;
  probability_percentage: number;
  reason: string;
}

export interface DemandForecastItem {
  item_sku: string;
  item_name: string;
  current_stock: number;
  predicted_demand_14d: number;
  recommended_action: string;
  confidence_level: string;
}

export interface Tenant {
  id: number;
  name: string;
  schema_name: string;
  plan: string;
  webhook_url: string | null;
  webhook_secret: string | null;
}

export interface Product {
  id: number;
  sku: string;
  name: string;
  description: string | null;
  category: string | null;
  item_type?: 'product' | 'service';
  unit_measure: string;
  sale_price: number;
  cost_price: number;
  current_stock: number;
  min_stock: number;
  is_active: boolean;
  stock_value: number;
  is_low_stock: boolean;
  created_at: string;
  updated_at: string;
}

export interface Supplier {
  id: number;
  name: string;
  nit: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  contact_person: string | null;
  notes: string | null;
  is_active: boolean;
  created_at: string;
}

export interface PurchaseItem {
  product_id: number;
  sku?: string;
  name?: string;
  quantity: number;
  unit_cost: number;
  subtotal?: number;
}

export interface Purchase {
  id: number;
  supplier_id: number | null;
  supplier_name: string | null;
  purchase_number: string;
  items: PurchaseItem[];
  subtotal: number;
  tax: number;
  total: number;
  notes: string | null;
  created_by: string | null;
  created_at: string;
}

export interface InventoryMovement {
  id: number;
  product_id: number;
  product_name: string;
  product_sku: string;
  movement_type: 'entry' | 'exit' | 'adjustment';
  quantity: number;
  unit_cost: number;
  reference_type: string;
  reference_id: number | null;
  notes: string | null;
  created_by: string | null;
  created_at: string;
}

export interface LowStockAlert {
  product_id: number;
  sku: string;
  name: string;
  current_stock: number;
  min_stock: number;
  deficit: number;
}

export interface InventoryDashboard {
  total_products: number;
  total_inventory_value: number;
  total_units_in_stock: number;
  low_stock_count: number;
  low_stock_items: LowStockAlert[];
  top_products_by_stock: Array<{
    sku: string;
    name: string;
    stock: number;
    unit_measure: string;
  }>;
}

export interface AccountingEntry {
  id: number;
  entry_type: 'income' | 'expense';
  amount: number;
  category: string;
  description: string;
  reference_type: string | null;
  reference_id: number | null;
  reference_number?: string | null;
  supplier_name?: string | null;
  supplier_nit?: string | null;
  retention_amount?: number;
  entry_date: string;
  created_by: string | null;
  created_at: string;
}

export interface DailyCashFlowItem {
  date: string;
  income: number;
  expense: number;
  net: number;
}

export interface CategoryBreakdownItem {
  category: string;
  total: number;
  percentage: number;
  count: number;
}

export interface AccountingDashboard {
  current_month: string;
  month_income: number;
  month_expenses: number;
  month_net_profit: number;
  is_profitable: boolean;
  income_count: number;
  expense_count: number;
  daily_cash_flow: DailyCashFlowItem[];
  expenses_by_category: CategoryBreakdownItem[];
  recent_entries: AccountingEntry[];
}

export interface MonthlyPnL {
  month: string;
  gross_revenue: number;
  cost_of_goods_sold: number;
  gross_profit: number;
  gross_margin_percentage: number;
  operating_expenses: number;
  net_operating_income: number;
  net_margin_percentage: number;
}

export interface QuoteItem {
  description: string;
  quantity: number;
  unit_price: number;
  discount?: number;
  subtotal?: number;
  sku?: string;
  item_type?: 'service' | 'product';
}

export interface Quote {
  id: number;
  quote_number: string;
  contact_id?: number | null;
  contact_name?: string | null;
  title: string;
  status: 'draft' | 'sent' | 'approved' | 'rejected' | 'invoiced';
  subtotal: number;
  tax_rate: number;
  tax: number;
  discount: number;
  total: number;
  items: QuoteItem[];
  terms?: string | null;
  notes?: string | null;
  issued_at: string;
  valid_until: string;
  updated_at: string;
  invoice_id?: number | null;
  invoice_number?: string | null;
  version?: number;
  approval_token?: string | null;
  approval_url?: string | null;
  approved_at?: string | null;
  approved_by_name?: string | null;
}

export interface PublicQuoteData {
  quote_number: string;
  version: number;
  title: string;
  status: string;
  tenant_name: string;
  company_nit?: string | null;
  company_phone?: string | null;
  bank_account_info?: string | null;
  contact_name?: string | null;
  subtotal: number;
  tax_rate: number;
  tax: number;
  discount: number;
  total: number;
  items: QuoteItem[];
  terms?: string | null;
  notes?: string | null;
  issued_at: string;
  valid_until: string;
  approved_at?: string | null;
  approved_by_name?: string | null;
  pdf_url: string;
  advance_payment_url?: string | null;
  advance_payment_reference?: string | null;
}

export interface AccountantPackRow {
  fecha: string;
  tipo_comprobante: string;
  numero_documento: string;
  tercero_nombre: string;
  tercero_nit: string;
  cuenta_puc: string;
  descripcion: string;
  debito: number;
  credito: number;
  base_iva: number;
  retefuente: number;
  reteica: number;
  neto: number;
}

export interface AccountantPackResponse {
  tenant_name: string;
  month: string;
  summary: {
    sales_subtotal: number;
    iva_generated: number;
    retefuente: number;
    reteica: number;
    collected: number;
    expenses: number;
    net_cash: number;
    rows_count: number;
  };
  rows: AccountantPackRow[];
  csv_url?: string;
}

export interface QuoteCreatePayload {
  contact_id?: number | null;
  title: string;
  items: QuoteItem[];
  tax_rate?: number;
  discount?: number;
  terms?: string;
  notes?: string;
  valid_until?: string;
}

export interface QuoteUpdatePayload {
  contact_id?: number | null;
  title?: string;
  items?: QuoteItem[];
  tax_rate?: number;
  discount?: number;
  terms?: string;
  notes?: string;
  status?: string;
  valid_until?: string;
}

export interface ConvertToInvoiceResponse {
  quote_id: number;
  quote_number: string;
  status: string;
  invoice_id: number;
  invoice_number: string;
  total: number;
  cufe?: string | null;
  message: string;
}


export interface PaymentItem {
  id: number;
  payment_number: string;
  contact_id?: number | null;
  contact_name?: string | null;
  quote_id?: number | null;
  quote_number?: string | null;
  invoice_id?: number | null;
  invoice_number?: string | null;
  payment_type: 'payment' | 'advance' | string;
  amount: number;
  payment_method: string;
  status: string;
  reference?: string | null;
  notes?: string | null;
  payment_date: string;
  created_at: string;
}

export interface PaymentCreatePayload {
  invoice_id?: number;
  quote_id?: number;
  amount: number;
  payment_method: string;
  reference?: string;
  notes?: string;
}

export interface PaymentLinkItem {
  id: number;
  reference: string;
  provider: string;
  contact_id?: number | null;
  contact_name?: string | null;
  quote_id?: number | null;
  quote_number?: string | null;
  invoice_id?: number | null;
  invoice_number?: string | null;
  amount: number;
  currency: string;
  description: string;
  payment_url: string;
  status: 'pending' | 'paid' | 'expired' | 'cancelled' | string;
  expires_at: string;
  paid_at?: string | null;
  payment_id?: number | null;
  created_at: string;
}

export interface PaymentLinkCreatePayload {
  invoice_id?: number;
  quote_id?: number;
  amount?: number;
  description?: string;
  expires_in_hours?: number;
}

export interface PublicPaymentLink {
  reference: string;
  tenant_name: string;
  provider: string;
  amount: number;
  currency: string;
  description: string;
  status: 'pending' | 'paid' | 'expired' | 'cancelled' | string;
  expires_at: string;
  paid_at?: string | null;
  environment: string;
  qr_payload?: string | null;
  qr_generated_at?: string | null;
  payment_rail?: string;
  supports_qr?: boolean;
  max_qr_amount?: number;
  suggested_splits?: number;
  rail_message?: string | null;
  bank_account_info?: string | null;
}

export interface AgingBuckets {
  current: number;
  days_1_30: number;
  days_31_60: number;
  days_60_plus: number;
}

export interface ReceivableItem {
  invoice_id: number;
  invoice_number: string;
  contact_id?: number | null;
  contact_name?: string | null;
  contact_phone?: string | null;
  issued_at: string;
  due_date?: string | null;
  total: number;
  amount_paid: number;
  balance_due: number;
  payment_status: 'pending' | 'partial' | 'paid' | 'overdue' | string;
  aging_bucket: 'current' | 'days_1_30' | 'days_31_60' | 'days_60_plus' | string;
  active_link_id?: number | null;
  active_link_url?: string | null;
  active_link_reference?: string | null;
}

export interface QuoteAdvanceItem {
  quote_id: number;
  quote_number: string;
  title: string;
  status: string;
  contact_id?: number | null;
  contact_name?: string | null;
  contact_phone?: string | null;
  total: number;
  advance_paid: number;
  balance_due: number;
  valid_until: string;
  active_link_id?: number | null;
  active_link_url?: string | null;
  active_link_reference?: string | null;
}

export interface ReceivablesSummary {
  total_receivable: number;
  overdue_amount: number;
  collected_month: number;
  advances_held: number;
  open_invoices_count: number;
  overdue_invoices_count: number;
  aging_buckets: AgingBuckets;
  items: ReceivableItem[];
  quote_advances: QuoteAdvanceItem[];
}
