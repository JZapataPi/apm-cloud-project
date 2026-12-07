import { lazy } from 'react';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { ProtectedRoute } from './auth/ProtectedRoute';
import { AppShell } from './components/layout/AppShell';
import LoginPage from './pages/LoginPage';
import NotFoundPage from './pages/NotFoundPage';
import { pageLoaders } from './pages/loaders';

const DashboardPage = lazy(pageLoaders.dashboard);
const OrdersPage = lazy(pageLoaders.orders);
const OrderDetailPage = lazy(pageLoaders.orderDetail);
const BatchesPage = lazy(pageLoaders.batches);
const BatchDetailPage = lazy(pageLoaders.batchDetail);
const RecipesPage = lazy(pageLoaders.recipes);
const RecipeDetailPage = lazy(pageLoaders.recipeDetail);
const InventoryPage = lazy(pageLoaders.inventory);
const PurchasingPage = lazy(pageLoaders.purchasing);
const SalesPage = lazy(pageLoaders.sales);
const QualityPage = lazy(pageLoaders.quality);
const AlarmsPage = lazy(pageLoaders.alarms);
const ReportsPage = lazy(pageLoaders.reports);
const SettingsPage = lazy(pageLoaders.settings);

export default function App() {
  return (
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<ProtectedRoute />}>
          <Route element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="ordenes" element={<OrdersPage />} />
            <Route path="ordenes/:id" element={<OrderDetailPage />} />
            <Route path="lotes" element={<BatchesPage />} />
            <Route path="lotes/:id" element={<BatchDetailPage />} />
            <Route path="recetas" element={<RecipesPage />} />
            <Route path="recetas/:code" element={<RecipeDetailPage />} />
            <Route path="inventario" element={<InventoryPage />} />
            <Route path="compras" element={<PurchasingPage />} />
            <Route path="ventas" element={<SalesPage />} />
            <Route path="calidad" element={<QualityPage />} />
            <Route path="alarmas" element={<AlarmsPage />} />
            <Route path="reportes" element={<ReportsPage />} />
            <Route path="configuracion" element={<SettingsPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
