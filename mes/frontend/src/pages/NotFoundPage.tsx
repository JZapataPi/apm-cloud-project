import { Link } from 'react-router-dom';

export default function NotFoundPage() {
  return (
    <div className="not-found">
      <h1>Página no encontrada</h1>
      <p className="page-header__sub">La dirección no corresponde a ninguna sección del MES. Revise el enlace o vuelva al panel.</p>
      <Link className="btn btn--primary" to="/">
        Ir al panel
      </Link>
    </div>
  );
}
