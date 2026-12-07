import type { Role } from '../api/types';

// Mirrors the backend role rules (app/api/deps.py). Admin can do everything.
type MaybeRole = Role | null | undefined;

export const isAdmin = (role: MaybeRole) => role === 'admin';

/** Production orders CRUD, status changes and batch linking. */
export const canWriteOrders = (role: MaybeRole) => role === 'admin' || role === 'operador';

/** Inventory items, movements and batch consumption. */
export const canWriteInventory = (role: MaybeRole) => role === 'admin' || role === 'operador';

/** Quality checks creation. */
export const canWriteQuality = (role: MaybeRole) => role === 'admin' || role === 'calidad';

/** Recipe edits and user management. */
export const canEditRecipes = isAdmin;
export const canManageUsers = isAdmin;

/** Suppliers, customers, purchase and sales orders. */
export const canWriteErp = (role: MaybeRole) => role === 'admin' || role === 'operador';

/** Raw-milk reception at the platform (operators and quality). */
export const canReceiveMilk = (role: MaybeRole) => role === 'admin' || role === 'operador' || role === 'calidad';
