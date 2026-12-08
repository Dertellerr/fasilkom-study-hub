"use client";

import { useEffect, useState, type FormEvent } from "react";

export type ScheduleDraft = {
  courseName: string;
  courseCode: string;
  className: string;
  dayOfWeek: number;
  startTime: string;
  endTime: string;
  room: string;
  lecturer: string;
  term: string;
};

export type ScheduleInitial = Partial<ScheduleDraft> & {
  id?: number;
  scheduledDate?: string | null;
};

// Tanggal "YYYY-MM-DD" -> label id-ID tanpa geser zona waktu.
function formatScheduledDate(value: string): string {
  const [year, month, day] = value.split("-").map(Number);
  if (!year || !month || !day) return value;
  return new Intl.DateTimeFormat("id-ID", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date(year, month - 1, day));
}

const DAY_OPTIONS = [
  { value: 1, label: "SENIN" },
  { value: 2, label: "SELASA" },
  { value: 3, label: "RABU" },
  { value: 4, label: "KAMIS" },
  { value: 5, label: "JUMAT" },
  { value: 6, label: "SABTU" },
  { value: 7, label: "MINGGU" },
];

export default function ScheduleModal({
  initial,
  saving,
  error,
  weekNote,
  onClose,
  onSubmit,
}: {
  initial?: ScheduleInitial | null;
  saving: boolean;
  error: string | null;
  // Penjelasan minggu tujuan saat menambah jadwal manual baru.
  weekNote?: string;
  onClose: () => void;
  onSubmit: (draft: ScheduleDraft) => void;
}) {
  const editing = Boolean(initial?.id);

  const [courseName, setCourseName] = useState(initial?.courseName ?? "");
  const [courseCode, setCourseCode] = useState(initial?.courseCode ?? "");
  const [className, setClassName] = useState(initial?.className ?? "");
  const [dayOfWeek, setDayOfWeek] = useState(initial?.dayOfWeek ?? 1);
  const [startTime, setStartTime] = useState(initial?.startTime ?? "08:00");
  const [endTime, setEndTime] = useState(initial?.endTime ?? "09:40");
  const [room, setRoom] = useState(initial?.room ?? "");
  const [lecturer, setLecturer] = useState(initial?.lecturer ?? "");
  const [term, setTerm] = useState(initial?.term ?? "");

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !saving) onClose();
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose, saving]);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSubmit({
      courseName: courseName.trim(),
      courseCode: courseCode.trim(),
      className: className.trim(),
      dayOfWeek,
      startTime,
      endTime,
      room: room.trim(),
      lecturer: lecturer.trim(),
      term: term.trim(),
    });
  }

  return (
    <div
      className="sp-modal-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !saving) onClose();
      }}
    >
      <div
        className="sp-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="schedule-modal-title"
      >
        <div className="sp-modal-head">
          <h2 id="schedule-modal-title" className="sp-modal-title">
            {editing ? "UBAH JADWAL" : "TAMBAH JADWAL"}
          </h2>
          <button
            type="button"
            className="sp-modal-close"
            onClick={onClose}
            disabled={saving}
            aria-label="Tutup modal jadwal"
          >
            ×
          </button>
        </div>

        <form className="sp-modal-form" onSubmit={handleSubmit}>
          <label className="sp-field">
            <span className="sp-label">NAMA MATA KULIAH</span>
            <input
              className="sp-input"
              type="text"
              value={courseName}
              onChange={(event) => setCourseName(event.target.value)}
              maxLength={200}
              placeholder="Mis. Kalkulus 1"
              autoFocus
              disabled={saving}
              required
            />
          </label>

          <div className="sp-row sp-row-tight">
            <label className="sp-field" style={{ flex: 1 }}>
              <span className="sp-label">KODE MK</span>
              <input
                className="sp-input"
                type="text"
                value={courseCode}
                onChange={(event) => setCourseCode(event.target.value)}
                maxLength={40}
                placeholder="CSGE601020"
                disabled={saving}
              />
            </label>

            <label className="sp-field" style={{ flex: 1 }}>
              <span className="sp-label">KELAS</span>
              <input
                className="sp-input"
                type="text"
                value={className}
                onChange={(event) => setClassName(event.target.value)}
                maxLength={60}
                placeholder="A"
                disabled={saving}
              />
            </label>
          </div>

          <label className="sp-field">
            <span className="sp-label">HARI</span>
            <select
              className="sp-input"
              value={dayOfWeek}
              onChange={(event) => setDayOfWeek(Number(event.target.value))}
              disabled={saving}
              required
            >
              {DAY_OPTIONS.map((day) => (
                <option key={day.value} value={day.value}>
                  {day.label}
                </option>
              ))}
            </select>
          </label>

          <div className="sp-row sp-row-tight">
            <label className="sp-field" style={{ flex: 1 }}>
              <span className="sp-label">MULAI</span>
              <input
                className="sp-input"
                type="time"
                value={startTime}
                onChange={(event) => setStartTime(event.target.value)}
                disabled={saving}
                required
              />
            </label>

            <label className="sp-field" style={{ flex: 1 }}>
              <span className="sp-label">SELESAI</span>
              <input
                className="sp-input"
                type="time"
                value={endTime}
                onChange={(event) => setEndTime(event.target.value)}
                disabled={saving}
                required
              />
            </label>
          </div>

          <div className="sp-row sp-row-tight">
            <label className="sp-field" style={{ flex: 1 }}>
              <span className="sp-label">RUANG</span>
              <input
                className="sp-input"
                type="text"
                value={room}
                onChange={(event) => setRoom(event.target.value)}
                maxLength={120}
                placeholder="A.201"
                disabled={saving}
              />
            </label>

            <label className="sp-field" style={{ flex: 1 }}>
              <span className="sp-label">SEMESTER</span>
              <input
                className="sp-input"
                type="text"
                value={term}
                onChange={(event) => setTerm(event.target.value)}
                maxLength={40}
                placeholder="2026/2027-1"
                disabled={saving}
              />
            </label>
          </div>

          <label className="sp-field">
            <span className="sp-label">DOSEN</span>
            <input
              className="sp-input"
              type="text"
              value={lecturer}
              onChange={(event) => setLecturer(event.target.value)}
              maxLength={200}
              placeholder="Nama dosen pengampu"
              disabled={saving}
            />
          </label>

          {!editing && weekNote && (
            <p className="sp-card-sub" role="note">
              {weekNote}
            </p>
          )}
          {editing && initial?.scheduledDate && (
            <p className="sp-card-sub" role="note">
              Jadwal khusus pada {formatScheduledDate(initial.scheduledDate)}.
              Mengubah hari memindahkan tanggal dalam minggu yang sama.
            </p>
          )}

          {error && (
            <p className="sp-modal-error" role="alert">
              {error}
            </p>
          )}

          <div className="sp-modal-actions">
            <button
              type="button"
              className="sp-btn sp-white"
              onClick={onClose}
              disabled={saving}
            >
              BATAL
            </button>
            <button
              type="submit"
              className="sp-btn sp-tangerine"
              disabled={saving}
            >
              {saving
                ? "MENYIMPAN..."
                : editing
                  ? "SIMPAN PERUBAHAN"
                  : "SIMPAN JADWAL"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
