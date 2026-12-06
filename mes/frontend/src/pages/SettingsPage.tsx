import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { errorMessage } from '../api/client';
import { createUser, listUsers, updateUser } from '../api/endpoints';
import type { Role, User } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { canManageUsers } from '../auth/roles';
import { Icon } from '../components/Icon';
import { Field, Panel } from '../components/ui/Controls';
import { DataTable, type Column } from '../components/ui/DataTable';
import { Modal } from '../components/ui/Modal';
import { Pagination } from '../components/ui/Pagination';
import { StatusBadge } from '../components/ui/StatusBadge';
import { useToast } from '../components/ui/Toast';
import { useUrlState } from '../hooks/useUrlState';
import { API_BASE, PLANT_TIME_ZONE, SCADA_URL, TENANT_NAME } from '../lib/config';
import { ROLE_LABEL, roleLabel } from '../lib/labels';
import { focusFirstInvalid } from '../lib/forms';

const ROLES = Object.keys(ROLE_LABEL) as Role[];
const ROLE_HELP: Record<Role, string> = {
  admin: 'Todo, incluidas recetas y usuarios.',
  operador: 'Órdenes de producción e inventario.',
  calidad: 'Controles de calidad.',
};
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

const apiOrigin = API_BASE || (typeof window !== 'undefined' ? window.location.origin : '');
const docsUrl = `${API_BASE}/docs`;

function UserForm({ user, currentUserId, onClose }: { user?: User; currentUserId: number; onClose: () => void }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const isSelf = user?.id === currentUserId;
  const [email, setEmail] = useState(user?.email ?? '');
  const [name, setName] = useState(user?.name ?? '');
  const [role, setRole] = useState<Role>(user?.role ?? 'operador');
  const [active, setActive] = useState(user?.is_active ?? true);
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>({});

  const mutation = useMutation({
    mutationFn: () => {
      if (user) {
        return updateUser(user.id, {
          name: name.trim(),
          role,
          is_active: active,
          ...(password ? { password } : {}),
        });
      }
      return createUser({ email: email.trim().toLowerCase(), name: name.trim(), role, password });
    },
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: ['users'] });
      toast.success(user ? `Usuario ${saved.email} actualizado.` : `Usuario ${saved.email} creado.`);
      onClose();
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const found: Record<string, string> = {};
    if (!user && !EMAIL_RE.test(email.trim())) found.email = 'Ingrese un correo válido.';
    if (!name.trim()) found.name = 'Indique el nombre.';
    if (!user && password.length < 8) found.password = 'Mínimo 8 caracteres.';
    if (user && password && password.length < 8) found.password = 'Mínimo 8 caracteres.';
    if (password.length > 72) found.password = 'Máximo 72 caracteres.';
    setErrors(found);
    if (Object.keys(found).length > 0) {
      focusFirstInvalid(e.currentTarget);
      return;
    }
    mutation.mutate();
  };

  return (
    <form onSubmit={onSubmit} noValidate>
      <div className="modal__body">
        <div className="form-grid">
          <Field label="Correo" name="email" className="span-2" error={errors.email} hint={user ? 'El correo no se puede cambiar.' : undefined}>
            {(p) => (
              <input
                {...p}
                type="email"
                inputMode="email"
                spellCheck={false}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                disabled={Boolean(user)}
              />
            )}
          </Field>
          <Field label="Nombre" name="name" className="span-2" error={errors.name}>
            {(p) => <input {...p} type="text" maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />}
          </Field>
          <Field label="Rol" name="role" error={errors.role} hint={isSelf ? 'No puede quitarse el rol de administrador.' : ROLE_HELP[role]}>
            {(p) => (
              <select {...p} value={role} onChange={(e) => setRole(e.target.value as Role)} disabled={isSelf}>
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {ROLE_LABEL[r]}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <Field
            label={user ? 'Nueva contraseña' : 'Contraseña'}
            name="password"
            error={errors.password}
            hint={user ? 'Déjela vacía para conservar la actual.' : 'Mínimo 8 caracteres.'}
          >
            {(p) => (
              <input {...p} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
            )}
          </Field>
          {user ? (
            <label className="check span-2">
              <input type="checkbox" name="is_active" checked={active} onChange={(e) => setActive(e.target.checked)} disabled={isSelf} />
              Usuario activo (puede iniciar sesión)
            </label>
          ) : null}
        </div>
      </div>
      <div className="modal__actions">
        <button type="button" className="btn" onClick={onClose} disabled={mutation.isPending}>
          Cancelar
        </button>
        <button type="submit" className="btn btn--primary" disabled={mutation.isPending}>
          {mutation.isPending ? 'Guardando…' : user ? 'Guardar cambios' : 'Crear usuario'}
        </button>
      </div>
    </form>
  );
}

function UsersPanel({ currentUserId }: { currentUserId: number }) {
  const { page, pageSize, update } = useUrlState();
  const [modal, setModal] = useState<{ open: boolean; user?: User }>({ open: false });
  const query = useQuery({
    queryKey: ['users', page, pageSize],
    queryFn: ({ signal }) => listUsers({ page, page_size: pageSize }, signal),
    placeholderData: keepPreviousData,
  });

  const columns: Column<User>[] = [
    { key: 'name', header: 'Nombre', render: (u) => <span className="cell-strong">{u.name ?? '—'}</span> },
    { key: 'email', header: 'Correo', render: (u) => u.email },
    { key: 'role', header: 'Rol', render: (u) => roleLabel(u.role) },
    {
      key: 'active',
      header: 'Estado',
      render: (u) => (u.is_active ? <StatusBadge tone="info" label="Activo" /> : <StatusBadge tone="neutral" label="Inactivo" />),
    },
    {
      key: 'actions',
      header: <span className="visually-hidden">Acciones</span>,
      align: 'right',
      render: (u) => (
        <div className="row-actions">
          <button
            type="button"
            className="btn btn--small"
            onClick={() => setModal({ open: true, user: u })}
            aria-label={`Editar usuario ${u.email}`}
          >
            <Icon name="edit" />
            Editar
          </button>
        </div>
      ),
    },
  ];

  return (
    <Panel
      title="Usuarios"
      description="Cuentas con acceso al MES y sus roles."
      flush
      actions={
        <button type="button" className="btn btn--small btn--primary" onClick={() => setModal({ open: true })}>
          <Icon name="plus" />
          Nuevo usuario
        </button>
      }
    >
      <DataTable
        caption="Usuarios del MES"
        columns={columns}
        rows={query.data?.items}
        rowKey={(u) => u.id}
        isLoading={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        emptyTitle="Sin usuarios"
        footer={
          query.data ? (
            <Pagination
              page={page}
              pageSize={pageSize}
              total={query.data.total}
              isFetching={query.isFetching}
              onPageChange={(p) => update({ page: p })}
              onPageSizeChange={(size) => update({ size })}
            />
          ) : null
        }
      />
      <Modal
        open={modal.open}
        onClose={() => setModal({ open: false })}
        title={modal.user ? `Editar ${modal.user.email}` : 'Nuevo usuario'}
      >
        <UserForm user={modal.user} currentUserId={currentUserId} onClose={() => setModal({ open: false })} />
      </Modal>
    </Panel>
  );
}

export default function SettingsPage() {
  const { user } = useAuth();

  return (
    <div className="page">
      <div className="page-header">
        <div className="page-header__text">
          <h1>Configuración</h1>
          <p className="page-header__sub">Su perfil, datos del sistema y administración de usuarios.</p>
        </div>
      </div>

      <div className="grid-2">
        <Panel title="Perfil">
          {user ? (
            <dl className="facts">
              <div>
                <dt>Nombre</dt>
                <dd>{user.name ?? '—'}</dd>
              </div>
              <div>
                <dt>Correo</dt>
                <dd>{user.email}</dd>
              </div>
              <div>
                <dt>Rol</dt>
                <dd>{roleLabel(user.role)}</dd>
              </div>
              <div>
                <dt>Permisos</dt>
                <dd>{ROLE_HELP[user.role] ?? '—'}</dd>
              </div>
            </dl>
          ) : null}
        </Panel>

        <Panel title="Sistema">
          <dl className="facts">
            <div>
              <dt>Sitio operativo</dt>
              <dd>{TENANT_NAME}</dd>
            </div>
            <div>
              <dt>Zona horaria</dt>
              <dd>{PLANT_TIME_ZONE}</dd>
            </div>
            <div style={{ gridColumn: '1 / -1' }}>
              <dt>API del MES</dt>
              <dd className="code">
                {apiOrigin}
                {API_BASE ? '' : ' (mismo origen, nginx reenvía /api al backend)'}
              </dd>
            </div>
            <div>
              <dt>Documentación de la API</dt>
              <dd>
                <a href={docsUrl} target="_blank" rel="noreferrer" className="inline" style={{ gap: 6 }}>
                  Abrir /docs
                  <Icon name="external" size={14} />
                </a>
              </dd>
            </div>
            <div>
              <dt>SCADA (Node-RED)</dt>
              <dd>
                <a href={SCADA_URL} target="_blank" rel="noreferrer" className="inline" style={{ gap: 6 }}>
                  {SCADA_URL}
                  <Icon name="external" size={14} />
                </a>
              </dd>
            </div>
          </dl>
        </Panel>
      </div>

      <div className="notice">
        <Icon name="info" />
        <span>
          El MES lee la producción de la base de datos compartida con el SCADA y no envía comandos a la línea. El arranque,
          la parada y las metas se controlan desde el SCADA.
        </span>
      </div>

      {user && canManageUsers(user.role) ? <UsersPanel currentUserId={user.id} /> : null}
    </div>
  );
}
