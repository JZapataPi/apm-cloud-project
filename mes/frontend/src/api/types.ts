// Types mirror the Pydantic schemas in mes/backend/app/schemas/.
// Datetimes are ISO 8601 strings with offset; calendar dates are YYYY-MM-DD.

export type Role = 'admin' | 'operador' | 'calidad';
export type BatchStatus = 'RUNNING' | 'DONE' | 'CLOSED';
export type RouteCode = 'bags' | 'cups';
export type OrderStatus = 'DRAFT' | 'RELEASED' | 'IN_PROGRESS' | 'COMPLETED' | 'CANCELLED';
export type Severity = 'critical' | 'high' | 'medium';
export type Category = 'materia_prima' | 'empaque' | 'producto_terminado';
export type MovementType = 'IN' | 'OUT' | 'ADJUST';
export type QualityResult = 'CONFORME' | 'NO_CONFORME';

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

// ---- auth / users ----------------------------------------------------------

export interface User {
  id: number;
  email: string;
  name: string | null;
  role: Role;
  is_active: boolean;
}

export interface TokenOut {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface UserCreate {
  email: string;
  name: string;
  role: Role;
  password: string;
}

export interface UserUpdate {
  name?: string;
  role?: Role;
  is_active?: boolean;
  password?: string;
}

// ---- dashboard -------------------------------------------------------------

export interface KpiWindow {
  period: 'day' | 'shift';
  label: string;
  start: string;
  end: string;
}

export interface CurrentBatch {
  id: string;
  recipe: string | null;
  recipe_name: string | null;
  route: string | null;
  status: string | null;
  started_at: string | null;
  target_units: number | null;
  units_produced: number | null;
  units_packaged: number | null;
  progress_pct: number | null;
  oee: number | null;
  availability: number | null;
  performance: number | null;
  quality: number | null;
  rate_u_min: number | null;
  oee_ts: string | null;
}

export interface TagValue {
  tag: string;
  value: number | null;
  ts: string | null;
  stale: boolean;
}

export type MachineState = 'ON' | 'OFF' | 'SIN_DATOS';

export interface LineStatus {
  bags_machine: MachineState;
  cups_machine: MachineState;
  robot_state: number | null;
  robot_state_label: string;
  stale: boolean;
  last_update: string | null;
  counters: Record<string, number | null>;
  tags: TagValue[];
}

export interface Kpis {
  window: KpiWindow;
  generated_at: string;
  units_produced: number;
  units_packaged: number;
  running_batches: number;
  completed_batches: number;
  avg_oee: number | null;
  avg_availability: number | null;
  avg_performance: number | null;
  avg_quality: number | null;
  active_alarms: number;
  active_alarms_by_severity: Record<string, number>;
  current_batches: CurrentBatch[];
  line_status: LineStatus;
}

export interface OeePoint {
  bucket: string;
  availability: number | null;
  performance: number | null;
  quality: number | null;
  oee: number | null;
  rate_u_min: number | null;
  samples: number;
}

export interface ProductionByRecipe {
  recipe: string | null;
  recipe_name: string | null;
  units_produced: number;
  units_packaged: number;
  batches: number;
}

export interface Series {
  range: '24h' | '7d';
  bucket: string;
  start: string;
  end: string;
  oee: OeePoint[];
  production_by_recipe: ProductionByRecipe[];
}

// ---- recipes ---------------------------------------------------------------

export interface Recipe {
  code: string;
  name: string | null;
  route: string | null;
  fill_ml: number | null;
  speed_nominal: number | null;
  speed_ref_twin: number | null;
  target_units: number | null;
  units_per_box: number | null;
  flavor: string | null;
  presentation: string | null;
  fruit: string | null;
  sugar_pct: number | null;
}

export interface BomLine {
  item_id: number;
  sku: string;
  name: string;
  uom: string;
  category: string;
  qty_per_batch: number;
  unit_cost: number | null;
  line_cost: number | null;
}

export interface RecipeStats {
  batch_count: number;
  total_produced: number;
  total_packaged: number;
  avg_final_oee: number | null;
  last_batch_at: string | null;
}

export interface RecipeDetail extends Recipe {
  components: BomLine[];
  bom_cost: number | null;
  stats: RecipeStats;
  scada_notice: string;
}

export interface RecipeUpdateResult extends RecipeDetail {
  message: string;
}

export interface RecipeUpdate {
  name?: string;
  route?: RouteCode;
  fill_ml?: number;
  speed_nominal?: number;
  speed_ref_twin?: number;
  target_units?: number;
  units_per_box?: number;
  flavor?: string | null;
  presentation?: string | null;
  fruit?: string | null;
  sugar_pct?: number | null;
  confirm_speed_ref_twin_change?: boolean;
}

// ---- production orders -----------------------------------------------------

export interface OrderMetrics {
  batch_count: number;
  produced: number;
  packaged: number;
  compliance_pct: number | null;
  waste_units: number;
  waste_pct: number | null;
}

export interface Order {
  id: number;
  code: string;
  recipe_code: string;
  recipe_name: string | null;
  target_units: number;
  priority: number;
  status: OrderStatus;
  due_date: string | null;
  notes: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  created_by: string | null;
  allowed_transitions: OrderStatus[];
  metrics: OrderMetrics;
}

export interface OrderBatch {
  id: string;
  recipe: string | null;
  route: string | null;
  status: string | null;
  started_at: string | null;
  ended_at: string | null;
  target_units: number | null;
  units_produced: number | null;
  units_packaged: number | null;
  oee: number | null;
}

export interface OrderDetail extends Order {
  batches: OrderBatch[];
}

export interface OrderRef {
  id: number;
  code: string;
  status: OrderStatus;
}

export interface OrderCreate {
  code?: string;
  recipe_code: string;
  target_units: number;
  priority: number;
  due_date: string | null;
  notes: string | null;
}

export interface OrderUpdate {
  recipe_code?: string;
  target_units?: number;
  priority?: number;
  due_date?: string | null;
  notes?: string | null;
}

// ---- batches ---------------------------------------------------------------

export interface Batch {
  id: string;
  recipe: string | null;
  recipe_name: string | null;
  route: string | null;
  status: string | null;
  started_at: string | null;
  ended_at: string | null;
  target_units: number | null;
  units_produced: number | null;
  units_packaged: number | null;
  progress_pct: number | null;
  oee: number | null;
  availability: number | null;
  performance: number | null;
  quality: number | null;
  rate_u_min: number | null;
  order_id: number | null;
  order_code: string | null;
}

export interface OeeSample {
  id: number;
  ts: string;
  batch_id: string | null;
  recipe: string | null;
  availability: number | null;
  performance: number | null;
  quality: number | null;
  oee: number | null;
  rate_u_min: number | null;
}

export interface ConsumptionLine {
  item_id: number;
  sku: string;
  name: string;
  uom: string;
  category: string;
  qty_per_batch: number;
  theoretical_qty: number;
  current_stock: number | null;
  unit_cost: number | null;
}

export interface BatchConsumption {
  factor: number;
  registered: boolean;
  lines: ConsumptionLine[];
}

export interface BatchDetail extends Batch {
  recipe_info: Recipe | null;
  order: OrderRef | null;
  oee_samples: OeeSample[];
  alarms: Alarm[];
  quality_checks: QualityCheck[];
  consumption: BatchConsumption;
}

// ---- alarms ----------------------------------------------------------------

export interface Alarm {
  id: string;
  ts: string | null;
  code: string | null;
  severity: string | null;
  message: string | null;
  acked_at: string | null;
  cleared_at: string | null;
  active: boolean;
  acked: boolean;
}

// ---- quality ---------------------------------------------------------------

export interface QualityCheck {
  id: number;
  batch_id: string;
  checked_at: string;
  ph: number | null;
  fat_pct: number | null;
  temperature: number | null;
  result: string | null;
  notes: string | null;
  checked_by: string | null;
}

export interface QualityCheckCreate {
  batch_id: string;
  ph: number | null;
  fat_pct: number | null;
  temperature: number | null;
  result: QualityResult | null;
  notes: string | null;
}

export interface QualityRange {
  min: number;
  max: number;
  unit: string;
}

export interface QualityReference {
  ph: QualityRange;
  fat_pct: QualityRange;
  note: string;
}

// ---- inventory -------------------------------------------------------------

export interface InventoryItem {
  id: number;
  sku: string;
  name: string;
  category: Category;
  uom: string;
  current_stock: number;
  min_stock: number;
  unit_cost: number | null;
  low_stock: boolean;
  stock_value: number | null;
}

export interface ItemCreate {
  sku: string;
  name: string;
  category: Category;
  uom: string;
  current_stock: number;
  min_stock: number;
  unit_cost: number | null;
}

export interface ItemUpdate {
  sku?: string;
  name?: string;
  category?: Category;
  uom?: string;
  min_stock?: number;
  unit_cost?: number | null;
}

export interface Movement {
  id: number;
  item_id: number;
  sku: string;
  item_name: string;
  uom: string;
  type: MovementType;
  quantity: number;
  reason: string | null;
  ref: string | null;
  created_at: string;
  created_by: string | null;
}

export interface MovementResult extends Movement {
  new_stock: number;
}

export interface MovementCreate {
  item_id: number;
  type: MovementType;
  quantity: number;
  reason: string | null;
  ref: string | null;
}

export interface StockSummary {
  total_items: number;
  low_stock_count: number;
  total_value: number;
  by_category: Record<string, number>;
}

export interface StockOut {
  items: InventoryItem[];
  summary: StockSummary;
}

export interface ConsumeBatchResult {
  batch_id: string;
  recipe_code: string;
  factor: number;
  movements: MovementResult[];
}

// ---- reports ---------------------------------------------------------------

export interface ReportOut<Row> {
  group: string | null;
  start: string;
  end: string;
  rows: Row[];
}

export interface OeeReportRow {
  period: string | null;
  recipe: string | null;
  recipe_name: string | null;
  batches: number;
  availability: number | null;
  performance: number | null;
  quality: number | null;
  oee: number | null;
  rate_u_min: number | null;
  oee_min: number | null;
  oee_max: number | null;
}

export interface ProductionReportRow {
  period: string | null;
  recipe: string | null;
  recipe_name: string | null;
  batches: number;
  target_units: number;
  units_produced: number;
  units_packaged: number;
  waste_units: number;
  waste_pct: number | null;
}

export interface OrdersReportRow {
  id: number;
  code: string;
  recipe_code: string;
  recipe_name: string | null;
  status: OrderStatus;
  status_label: string;
  priority: number;
  target_units: number;
  due_date: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  batch_count: number;
  produced: number;
  packaged: number;
  compliance_pct: number | null;
  waste_units: number;
  waste_pct: number | null;
  on_time: boolean | null;
}
