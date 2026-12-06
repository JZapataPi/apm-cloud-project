import { useState } from 'react';
import { downloadCsv, errorMessage, type QueryParams } from '../../api/client';
import { Icon } from '../Icon';
import { useToast } from './Toast';

interface ExportCsvButtonProps {
  path: string;
  query: QueryParams;
  fallbackName: string;
  label?: string;
}

/** Downloads `?export=csv` with the Bearer token (fetch + Blob). */
export function ExportCsvButton({ path, query, fallbackName, label = 'Exportar CSV' }: ExportCsvButtonProps) {
  const toast = useToast();
  const [pending, setPending] = useState(false);

  const onClick = async () => {
    setPending(true);
    try {
      const name = await downloadCsv(path, query, fallbackName);
      toast.success(`Archivo ${name} descargado.`);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setPending(false);
    }
  };

  return (
    <button type="button" className="btn btn--small" onClick={() => void onClick()} disabled={pending}>
      <Icon name="download" />
      {pending ? 'Generando…' : label}
    </button>
  );
}
