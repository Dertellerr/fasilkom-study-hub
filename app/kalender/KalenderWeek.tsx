"use client";

import { useState, useSyncExternalStore } from "react";
import { ChipTabs } from "../components/Controls";
import { COLOR, SCHEDULE } from "../data";

type Week = "-1" | "0" | "1";

const noop = () => () => {};

const fmt = new Intl.DateTimeFormat("id-ID", {
  day: "numeric",
  month: "short",
  year: "numeric",
});

// Senin sampai Jumat dari minggu ke-`offset` relatif terhadap hari ini.
function weekRange(today: Date, offset: number) {
  const monday = new Date(today);
  const day = (today.getDay() + 6) % 7; // Senin = 0
  monday.setDate(today.getDate() - day + offset * 7);
  const friday = new Date(monday);
  friday.setDate(monday.getDate() + 4);
  return `${fmt.format(monday)} – ${fmt.format(friday)}`;
}

export default function KalenderWeek() {
  const [week, setWeek] = useState<Week>("0");
  // Tanggal hari ini baru dibaca di browser (di server bernilai null)
  // supaya tidak berbeda dengan hasil render di server.
  const todayKey = useSyncExternalStore(
    noop,
    () => new Date().toDateString(),
    () => null,
  );
  const today = todayKey ? new Date(todayKey) : null;

  return (
    <>
      <div className="sp-row sp-row-tight">
        <ChipTabs
          label="Pilih minggu"
          size={18}
          options={[
            { value: "-1", label: "< MINGGU LALU" },
            { value: "0", label: "MINGGU INI" },
            { value: "1", label: "MINGGU DEPAN >" },
          ]}
          value={week}
          onChange={setWeek}
          activeColor={COLOR.apricot}
        />
        {today && (
          <span className="sp-week" aria-live="polite">
            {weekRange(today, Number(week))}
          </span>
        )}
      </div>

      <div className="sp-grid sp-cols5">
        {SCHEDULE.map((d) => (
          <section key={d.day} className="sp-col">
            <h2
              className="sp-chip sp-fs22"
              style={{ background: d.color, margin: 0 }}
            >
              {d.day}
            </h2>
            {d.classes.map((c) => (
              <article key={c.time + c.matkul} className="sp-card">
                <span
                  className="sp-chip sp-fs14"
                  style={{ background: d.color }}
                >
                  {c.time}
                </span>
                <h3 className="sp-card-title">{c.matkul}</h3>
                <p className="sp-card-sub">{c.room}</p>
              </article>
            ))}
          </section>
        ))}
      </div>
    </>
  );
}
