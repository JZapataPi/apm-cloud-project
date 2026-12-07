import { useQuery } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { errorMessage } from '../api/client';
import { getDemoInfo } from '../api/endpoints';
import type { Role } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { Icon } from '../components/Icon';
import { useToast } from '../components/ui/Toast';
import { TENANT_NAME } from '../lib/config';

const DEMO_HINT: Record<Role, string> = {
  admin: 'Todo, incluidas recetas y usuarios',
  operador: 'Órdenes, inventario, compras y ventas',
  calidad: 'Controles de calidad y recepción de leche',
};

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

interface Errors {
  email?: string;
  password?: string;
}

function validate(email: string, password: string): Errors {
  const errors: Errors = {};
  if (!email.trim()) errors.email = 'Ingrese su correo.';
  else if (!EMAIL_RE.test(email.trim())) errors.email = 'Ingrese un correo válido, por ejemplo admin@hacienda.local.';
  if (!password) errors.password = 'Ingrese su contraseña.';
  return errors;
}

export default function LoginPage() {
  const { status, login, loginAs } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from || '/';

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const demo = useQuery({
    queryKey: ['auth', 'demo'],
    queryFn: ({ signal }) => getDemoInfo(signal),
    staleTime: Infinity,
    retry: false,
  });
  const demoRoles = demo.data?.enabled ? demo.data.roles : [];

  if (status === 'authenticated') return <Navigate to={from} replace />;

  const enterAs = async (role: Role) => {
    setFormError(null);
    setPending(true);
    try {
      const user = await loginAs(role);
      toast.success(`Bienvenido, ${user.name || user.email}.`);
      navigate(from, { replace: true });
    } catch (err) {
      const message = errorMessage(err);
      setFormError(message);
      toast.error(message);
      setPending(false);
    }
  };

  const onSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const found = validate(email, password);
    setErrors(found);
    setFormError(null);
    if (found.email || found.password) {
      const field = found.email ? 'login-email' : 'login-password';
      document.getElementById(field)?.focus();
      return;
    }
    setPending(true);
    try {
      const user = await login(email.trim(), password);
      toast.success(`Bienvenido, ${user.name || user.email}.`);
      navigate(from, { replace: true });
    } catch (err) {
      const message = errorMessage(err);
      setFormError(message);
      toast.error(message);
      setPending(false);
    }
  };

  return (
    <div className="login">
      <aside className="login__aside">
        <div className="stack" style={{ gap: 16 }}>
          <p className="login__pitch">Planificación y trazabilidad de la línea de yogur.</p>
          <p>
            Órdenes de producción, lotes, inventario y calidad de {TENANT_NAME}, con los datos reales que
            registra el SCADA de la planta.
          </p>
        </div>
        <ul className="login__stations" aria-label="Equipos conectados">
          <li>
            <strong>EMP-401</strong>
            <span>Máquina de bolsas, yogur bebible 200 ml</span>
          </li>
          <li>
            <strong>LL-402</strong>
            <span>Envasadora de vasos 150 ml y 300 ml</span>
          </li>
          <li>
            <strong>Celda robótica ABB</strong>
            <span>Ciclos del robot y cajas al final de la línea</span>
          </li>
        </ul>
      </aside>

      <main className="login__main">
        <div className="login__card">
          <div className="login__brand">
            <img className="login__logo" src="/brand/logo_horizontal.svg" alt="Cremia Automations" width={220} height={76} />
            <div className="login__site">
              <strong translate="no">{TENANT_NAME}</strong>
              <span>Sitio operativo</span>
            </div>
          </div>

          {demoRoles.length > 0 ? (
            <section className="demo-access" aria-labelledby="demo-title">
              <h1 id="demo-title" style={{ fontSize: 'var(--text-lg)' }}>
                Acceso de demostración
              </h1>
              <p className="demo-access__note">Entre con un rol, sin contraseña.</p>
              <div className="demo-access__roles">
                {demoRoles.map((r) => (
                  <button key={r.role} type="button" className="demo-role" onClick={() => void enterAs(r.role)} disabled={pending}>
                    <strong>{r.name}</strong>
                    <span>{DEMO_HINT[r.role]}</span>
                  </button>
                ))}
              </div>
              <p className="demo-access__divider">
                <span>o con su cuenta</span>
              </p>
            </section>
          ) : null}

          <form onSubmit={onSubmit} noValidate aria-labelledby="login-title">
            {demoRoles.length > 0 ? (
              <h2 id="login-title" className="visually-hidden">
                Iniciar sesión con correo
              </h2>
            ) : (
              <h1 id="login-title" style={{ fontSize: 'var(--text-lg)' }}>
                Iniciar sesión
              </h1>
            )}
            {formError ? (
              <div className="notice notice--danger" role="alert">
                <Icon name="alert" />
                <span>{formError}</span>
              </div>
            ) : null}
            <div className="field">
              <label htmlFor="login-email">Correo</label>
              <input
                id="login-email"
                name="email"
                type="email"
                inputMode="email"
                autoComplete="username"
                spellCheck={false}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                aria-invalid={errors.email ? true : undefined}
                aria-describedby={errors.email ? 'login-email-error' : undefined}
                required
              />
              {errors.email ? (
                <span id="login-email-error" className="field__error">
                  {errors.email}
                </span>
              ) : null}
            </div>
            <div className="field">
              <label htmlFor="login-password">Contraseña</label>
              <input
                id="login-password"
                name="password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                aria-invalid={errors.password ? true : undefined}
                aria-describedby={errors.password ? 'login-password-error' : undefined}
                required
              />
              {errors.password ? (
                <span id="login-password-error" className="field__error">
                  {errors.password}
                </span>
              ) : null}
            </div>
            <button type="submit" className="btn btn--primary" disabled={pending}>
              {pending ? 'Ingresando…' : 'Iniciar sesión'}
            </button>
          </form>
          <p className="login__foot">
            Las cuentas las crea el administrador en Configuración. El acceso inicial de administrador se
            define con ADMIN_EMAIL y ADMIN_PASSWORD.
          </p>
        </div>
      </main>
    </div>
  );
}
