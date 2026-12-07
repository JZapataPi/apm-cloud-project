import type {
  BatchStatus,
  Category,
  CustomerChannel,
  MilkResult,
  PurchaseStatus,
  SalesStatus,
  SupplierKind,
  MovementType,
  OrderStatus,
  QualityResult,
  Role,
  RouteCode,
  Severity,
} from '../api/types';

export type BadgeTone = 'neutral' | 'info' | 'active' | 'solid' | 'warning' | 'danger' | 'critical';

interface LabelTone {
  label: string;
  tone: BadgeTone;
}

export const BATCH_STATUS: Record<BatchStatus, LabelTone> = {
  RUNNING: { label: 'En curso', tone: 'active' },
  DONE: { label: 'Completado', tone: 'info' },
  CLOSED: { label: 'Cerrado', tone: 'neutral' },
};

export const ORDER_STATUS: Record<OrderStatus, LabelTone> = {
  DRAFT: { label: 'Borrador', tone: 'neutral' },
  RELEASED: { label: 'Liberada', tone: 'info' },
  IN_PROGRESS: { label: 'En proceso', tone: 'active' },
  COMPLETED: { label: 'Completada', tone: 'solid' },
  CANCELLED: { label: 'Cancelada', tone: 'neutral' },
};

/** Button text for moving an order to each target status. */
export const ORDER_TRANSITION_ACTION: Record<OrderStatus, string> = {
  DRAFT: 'Volver a borrador',
  RELEASED: 'Liberar orden',
  IN_PROGRESS: 'Iniciar producción',
  COMPLETED: 'Completar orden',
  CANCELLED: 'Cancelar orden',
};

export const ORDER_STATUSES: OrderStatus[] = ['DRAFT', 'RELEASED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED'];

export const SEVERITY: Record<Severity, LabelTone> = {
  critical: { label: 'Crítica', tone: 'critical' },
  high: { label: 'Alta', tone: 'danger' },
  medium: { label: 'Media', tone: 'warning' },
};

export const ROUTE_LABEL: Record<RouteCode, string> = {
  bags: 'Bolsas (EMP-401)',
  cups: 'Vasos (LL-402)',
};

export const ROBOT_STATE: Record<number, string> = {
  0: 'Reposo',
  1: 'Operando',
  2: 'Parado',
};

export const ROLE_LABEL: Record<Role, string> = {
  admin: 'Administrador',
  operador: 'Operador',
  calidad: 'Calidad',
};

export const CATEGORY_LABEL: Record<Category, string> = {
  materia_prima: 'Materia prima',
  empaque: 'Empaque',
  producto_terminado: 'Producto terminado',
};

export const MOVEMENT_LABEL: Record<MovementType, string> = {
  IN: 'Entrada',
  OUT: 'Salida',
  ADJUST: 'Ajuste',
};

export const QUALITY_RESULT: Record<QualityResult, LabelTone> = {
  CONFORME: { label: 'Conforme', tone: 'info' },
  NO_CONFORME: { label: 'No conforme', tone: 'danger' },
};

function lookup<K extends string>(map: Record<K, LabelTone>, key: string | null | undefined): LabelTone {
  if (key && key in map) return map[key as K];
  return { label: key || 'Sin dato', tone: 'neutral' };
}

export const batchStatus = (s: string | null | undefined) => lookup(BATCH_STATUS, s);
export const orderStatus = (s: string | null | undefined) => lookup(ORDER_STATUS, s);
export const severity = (s: string | null | undefined) => lookup(SEVERITY, s);
export const qualityResult = (s: string | null | undefined) => lookup(QUALITY_RESULT, s);

export function routeLabel(route: string | null | undefined): string {
  if (route === 'bags' || route === 'cups') return ROUTE_LABEL[route];
  return route || '—';
}

export function roleLabel(role: string | null | undefined): string {
  if (role === 'admin' || role === 'operador' || role === 'calidad') return ROLE_LABEL[role];
  return role || '—';
}

export function categoryLabel(category: string | null | undefined): string {
  if (category && category in CATEGORY_LABEL) return CATEGORY_LABEL[category as Category];
  return category || '—';
}

export function movementLabel(type: string | null | undefined): string {
  if (type === 'IN' || type === 'OUT' || type === 'ADJUST') return MOVEMENT_LABEL[type];
  return type || '—';
}

export const PURCHASE_STATUS: Record<PurchaseStatus, LabelTone> = {
  DRAFT: { label: 'Borrador', tone: 'neutral' },
  SENT: { label: 'Enviada', tone: 'info' },
  RECEIVED: { label: 'Recibida', tone: 'solid' },
  CANCELLED: { label: 'Cancelada', tone: 'neutral' },
};

export const PURCHASE_ACTION: Record<PurchaseStatus, string> = {
  DRAFT: 'Volver a borrador',
  SENT: 'Enviar al proveedor',
  RECEIVED: 'Recibir mercancía',
  CANCELLED: 'Cancelar orden',
};

export const SALES_STATUS: Record<SalesStatus, LabelTone> = {
  PENDING: { label: 'Pendiente', tone: 'warning' },
  DISPATCHED: { label: 'Despachado', tone: 'solid' },
  CANCELLED: { label: 'Cancelado', tone: 'neutral' },
};

export const MILK_RESULT: Record<MilkResult, LabelTone> = {
  ACEPTADA: { label: 'Aceptada', tone: 'solid' },
  RECHAZADA: { label: 'Rechazada', tone: 'danger' },
};

export const SUPPLIER_KIND: Record<SupplierKind, string> = {
  leche: 'Leche cruda',
  insumos: 'Insumos',
  empaques: 'Empaques',
};

export const CUSTOMER_CHANNEL: Record<CustomerChannel, string> = {
  supermercado: 'Supermercado',
  tienda: 'Tienda',
  institucional: 'Institucional',
  distribuidor: 'Distribuidor',
};

export const purchaseStatus = (s: string | null | undefined) => lookup(PURCHASE_STATUS, s);
export const salesStatus = (s: string | null | undefined) => lookup(SALES_STATUS, s);
export const milkResult = (s: string | null | undefined) => lookup(MILK_RESULT, s);
