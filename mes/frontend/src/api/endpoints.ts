import { apiFetch, type QueryParams } from './client';
import type {
  Alarm,
  Batch,
  BatchDetail,
  ConsumeBatchResult,
  InventoryItem,
  ItemCreate,
  ItemUpdate,
  Kpis,
  Movement,
  MovementCreate,
  MovementResult,
  OeeReportRow,
  Order,
  OrderCreate,
  OrderDetail,
  OrderStatus,
  OrderUpdate,
  OrdersReportRow,
  Page,
  ProductionReportRow,
  QualityCheck,
  QualityCheckCreate,
  QualityReference,
  Recipe,
  RecipeDetail,
  RecipeUpdate,
  RecipeUpdateResult,
  ReportOut,
  Series,
  StockOut,
  TokenOut,
  User,
  UserCreate,
  UserUpdate,
} from './types';

type Signal = AbortSignal | undefined;
const enc = encodeURIComponent;

// ---- auth / users ----------------------------------------------------------

export const login = (email: string, password: string) =>
  apiFetch<TokenOut>('/api/auth/login', { method: 'POST', body: { email, password } });

export const getMe = (signal?: Signal) => apiFetch<User>('/api/auth/me', { signal });

export const listUsers = (query: QueryParams, signal?: Signal) =>
  apiFetch<Page<User>>('/api/users', { query, signal });

export const createUser = (body: UserCreate) => apiFetch<User>('/api/users', { method: 'POST', body });

export const updateUser = (id: number, body: UserUpdate) =>
  apiFetch<User>(`/api/users/${id}`, { method: 'PUT', body });

// ---- dashboard -------------------------------------------------------------

export const getKpis = (period: 'day' | 'shift', signal?: Signal) =>
  apiFetch<Kpis>('/api/dashboard/kpis', { query: { period }, signal });

export const getSeries = (range: '24h' | '7d', signal?: Signal) =>
  apiFetch<Series>('/api/dashboard/series', { query: { range }, signal });

// ---- recipes ---------------------------------------------------------------

export const listRecipes = (signal?: Signal) =>
  apiFetch<Page<Recipe>>('/api/recipes', { query: { page_size: 100 }, signal });

export const getRecipe = (code: string, signal?: Signal) =>
  apiFetch<RecipeDetail>(`/api/recipes/${enc(code)}`, { signal });

export const updateRecipe = (code: string, body: RecipeUpdate) =>
  apiFetch<RecipeUpdateResult>(`/api/recipes/${enc(code)}`, { method: 'PUT', body });

// ---- production orders -----------------------------------------------------

export const listOrders = (query: QueryParams, signal?: Signal) =>
  apiFetch<Page<Order>>('/api/production-orders', { query, signal });

export const getOrder = (id: number, signal?: Signal) =>
  apiFetch<OrderDetail>(`/api/production-orders/${id}`, { signal });

export const createOrder = (body: OrderCreate) =>
  apiFetch<OrderDetail>('/api/production-orders', { method: 'POST', body });

export const updateOrder = (id: number, body: OrderUpdate) =>
  apiFetch<OrderDetail>(`/api/production-orders/${id}`, { method: 'PUT', body });

export const deleteOrder = (id: number) =>
  apiFetch<void>(`/api/production-orders/${id}`, { method: 'DELETE' });

export const changeOrderStatus = (id: number, status: OrderStatus) =>
  apiFetch<OrderDetail>(`/api/production-orders/${id}/status`, { method: 'PATCH', body: { status } });

export const linkBatch = (orderId: number, batchId: string) =>
  apiFetch<OrderDetail>(`/api/production-orders/${orderId}/batches`, {
    method: 'POST',
    body: { batch_id: batchId },
  });

export const unlinkBatch = (orderId: number, batchId: string) =>
  apiFetch<OrderDetail>(`/api/production-orders/${orderId}/batches/${enc(batchId)}`, {
    method: 'DELETE',
  });

// ---- batches ---------------------------------------------------------------

export const listBatches = (query: QueryParams, signal?: Signal) =>
  apiFetch<Page<Batch>>('/api/batches', { query, signal });

export const getBatch = (id: string, signal?: Signal) =>
  apiFetch<BatchDetail>(`/api/batches/${enc(id)}`, { signal });

export const assignBatchToOrder = (batchId: string, orderId: number) =>
  apiFetch<BatchDetail>(`/api/batches/${enc(batchId)}/order`, {
    method: 'POST',
    body: { order_id: orderId },
  });

// ---- inventory -------------------------------------------------------------

export const getStock = (signal?: Signal) => apiFetch<StockOut>('/api/inventory/stock', { signal });

export const listItems = (query: QueryParams, signal?: Signal) =>
  apiFetch<Page<InventoryItem>>('/api/inventory/items', { query, signal });

export const createItem = (body: ItemCreate) =>
  apiFetch<InventoryItem>('/api/inventory/items', { method: 'POST', body });

export const updateItem = (id: number, body: ItemUpdate) =>
  apiFetch<InventoryItem>(`/api/inventory/items/${id}`, { method: 'PUT', body });

export const listMovements = (query: QueryParams, signal?: Signal) =>
  apiFetch<Page<Movement>>('/api/inventory/movements', { query, signal });

export const createMovement = (body: MovementCreate) =>
  apiFetch<MovementResult>('/api/inventory/movements', { method: 'POST', body });

export const consumeBatch = (batchId: string) =>
  apiFetch<ConsumeBatchResult>(`/api/inventory/consume-batch/${enc(batchId)}`, { method: 'POST' });

// ---- quality ---------------------------------------------------------------

export const getQualityReference = (signal?: Signal) =>
  apiFetch<QualityReference>('/api/quality/reference', { signal });

export const listQualityChecks = (query: QueryParams, signal?: Signal) =>
  apiFetch<Page<QualityCheck>>('/api/quality/checks', { query, signal });

export const createQualityCheck = (body: QualityCheckCreate) =>
  apiFetch<QualityCheck>('/api/quality/checks', { method: 'POST', body });

// ---- alarms (read-only: acknowledgement happens in the SCADA) ---------------

export const listAlarms = (query: QueryParams, signal?: Signal) =>
  apiFetch<Page<Alarm>>('/api/alarms', { query, signal });

// ---- reports ---------------------------------------------------------------

export const getOeeReport = (query: QueryParams, signal?: Signal) =>
  apiFetch<ReportOut<OeeReportRow>>('/api/reports/oee', { query, signal });

export const getProductionReport = (query: QueryParams, signal?: Signal) =>
  apiFetch<ReportOut<ProductionReportRow>>('/api/reports/production', { query, signal });

export const getOrdersReport = (query: QueryParams, signal?: Signal) =>
  apiFetch<ReportOut<OrdersReportRow>>('/api/reports/orders', { query, signal });
