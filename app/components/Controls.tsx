"use client";

// Kontrol filter bergaya chip piksel, dipakai di semua halaman fitur.

type Option<T extends string> = { value: T; label: string };

// Deretan chip yang bisa dipilih salah satu (mis. SEMUA / DOSEN / ASDOS).
export function ChipTabs<T extends string>({
  options,
  value,
  onChange,
  activeColor,
  idleColor = "#ffffff",
  size = 20,
  label,
}: {
  options: Option<T>[];
  value: T;
  onChange: (v: T) => void;
  activeColor: string;
  idleColor?: string;
  size?: 18 | 20;
  label: string;
}) {
  return (
    <div className="sp-tabs" role="group" aria-label={label}>
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button
            key={o.value}
            type="button"
            aria-pressed={on}
            onClick={() => onChange(o.value)}
            className={`sp-chip sp-chip-btn sp-fs${size}`}
            style={{ background: on ? activeColor : idleColor }}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

// Dropdown yang tampil seperti chip (mis. "SEMUA MATKUL").
export function ChipSelect<T extends string>({
  options,
  value,
  onChange,
  size = 16,
  label,
}: {
  options: Option<T>[];
  value: T;
  onChange: (v: T) => void;
  size?: 16 | 20;
  label: string;
}) {
  return (
    <select
      aria-label={label}
      value={value}
      onChange={(e) => onChange(e.target.value as T)}
      className={`sp-chip sp-select sp-fs${size}`}
    >
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );
}
