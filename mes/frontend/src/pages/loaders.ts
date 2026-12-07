// Page chunks are loaded on demand (Recharts only ships with the pages that chart).
// The sidebar calls these on hover/focus to preload the next page.
export const pageLoaders = {
  dashboard: () => import('./DashboardPage'),
  orders: () => import('./OrdersPage'),
  orderDetail: () => import('./OrderDetailPage'),
  batches: () => import('./BatchesPage'),
  batchDetail: () => import('./BatchDetailPage'),
  recipes: () => import('./RecipesPage'),
  recipeDetail: () => import('./RecipeDetailPage'),
  inventory: () => import('./InventoryPage'),
  purchasing: () => import('./PurchasingPage'),
  sales: () => import('./SalesPage'),
  quality: () => import('./QualityPage'),
  alarms: () => import('./AlarmsPage'),
  reports: () => import('./ReportsPage'),
  settings: () => import('./SettingsPage'),
} as const;

export type PageKey = keyof typeof pageLoaders;

export function preloadPage(key: PageKey): void {
  void pageLoaders[key]().catch(() => undefined);
}
