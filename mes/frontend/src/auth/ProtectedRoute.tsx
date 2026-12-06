import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { ErrorState, Skeleton } from '../components/ui/States';
import { useAuth } from './AuthContext';

export function ProtectedRoute() {
  const { status, error, retry, logout } = useAuth();
  const location = useLocation();

  if (status === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: `${location.pathname}${location.search}` }} />;
  }
  if (status === 'loading') {
    return (
      <div className="fullscreen-center" aria-busy="true" aria-label="Verificando sesión">
        <div className="stack" style={{ width: 'min(360px, 100%)' }}>
          <Skeleton height={44} width={160} />
          <Skeleton height={14} />
          <Skeleton height={14} width="70%" />
        </div>
      </div>
    );
  }
  if (status === 'error') {
    return (
      <div className="fullscreen-center">
        <div className="panel" style={{ width: 'min(480px, 100%)' }}>
          <ErrorState error={error} onRetry={retry} title="No se pudo verificar la sesión" />
          <div className="modal__actions">
            <button type="button" className="btn" onClick={logout}>
              Cerrar sesión
            </button>
          </div>
        </div>
      </div>
    );
  }
  return <Outlet />;
}
