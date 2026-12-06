import { useEffect, useId, useRef, type ReactNode } from 'react';
import { Icon } from '../Icon';

interface ModalProps {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  size?: 'default' | 'small';
  description?: string;
}

/**
 * Native <dialog> opened with showModal(): focus is trapped, Escape closes it and the
 * rest of the page becomes inert. Content is only mounted while open so forms reset.
 */
export function Modal({ open, title, onClose, children, size = 'default', description }: ModalProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const descId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      className={size === 'small' ? 'modal modal--small' : 'modal'}
      aria-labelledby={titleId}
      aria-describedby={description ? descId : undefined}
      onClose={onClose}
    >
      {open ? (
        <>
          <div className="modal__header">
            <h2 id={titleId}>{title}</h2>
            <button type="button" className="btn btn--quiet btn--icon" onClick={onClose} aria-label="Cerrar">
              <Icon name="close" size={18} />
            </button>
          </div>
          {description ? (
            <p id={descId} className="visually-hidden">
              {description}
            </p>
          ) : null}
          {children}
        </>
      ) : null}
    </dialog>
  );
}
