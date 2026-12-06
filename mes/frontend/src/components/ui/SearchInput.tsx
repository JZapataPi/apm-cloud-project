import { useEffect, useId, useRef, useState } from 'react';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';

interface SearchInputProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  delayMs?: number;
  name?: string;
}

/** Text search that reports its value after the user pauses typing. */
export function SearchInput({ label, value, onChange, placeholder, delayMs = 350, name = 'q' }: SearchInputProps) {
  const id = useId();
  const [text, setText] = useState(value);
  const debounced = useDebouncedValue(text, delayMs);
  const lastSent = useRef(value);
  const onChangeRef = useRef(onChange);

  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);

  useEffect(() => {
    const trimmed = debounced.trim();
    if (trimmed !== lastSent.current) {
      lastSent.current = trimmed;
      onChangeRef.current(trimmed);
    }
  }, [debounced]);

  // Sync when the value changes from outside (back button, "Limpiar filtros").
  useEffect(() => {
    if (value !== lastSent.current) {
      lastSent.current = value;
      setText(value);
    }
  }, [value]);

  return (
    <div className="field field--grow">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        name={name}
        type="search"
        value={text}
        placeholder={placeholder}
        autoComplete="off"
        spellCheck={false}
        onChange={(e) => setText(e.target.value)}
      />
    </div>
  );
}
