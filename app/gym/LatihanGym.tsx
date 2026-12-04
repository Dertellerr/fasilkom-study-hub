"use client";

import { useState } from "react";
import { Pixelify_Sans } from "next/font/google";
import styles from "./LatihanGym.module.css";

const pixelFont = Pixelify_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
});

/* ---------- Tipe data ---------- */

export type OpsiSoal = {
  id: string; // id tetap, misalnya "a", "b", "c", "d"
  teks: string;
};

export type Soal = {
  id: string;
  mataKuliah: string;
  topik: string;
  kesulitan: string; // "Mudah" | "Sedang" | "Sulit"
  pertanyaan: string;
  opsi: OpsiSoal[];
  jawabanBenar: string; // id opsi yang benar (bukan huruf A/B/C/D)
  pembahasan?: string;
  petunjuk?: string;
};

type StatusSoal = "belum" | "benar" | "salah" | "dilewati";

type Props = {
  namaLatihan: string;
  soal: Soal[];
  mode?: string;
  onKeluar?: () => void;
};

const HURUF = ["A", "B", "C", "D", "E", "F"];

/* ---------- Komponen utama ---------- */

export default function LatihanGym({
  namaLatihan,
  soal,
  mode = "Latihan",
  onKeluar,
}: Props) {
  const total = soal.length;
  const [indeks, setIndeks] = useState(0);
  const [pilihan, setPilihan] = useState<Record<string, string>>({});
  const [status, setStatus] = useState<Record<string, StatusSoal>>({});
  const [streak, setStreak] = useState(0);
  const [tampilPetunjuk, setTampilPetunjuk] = useState(false);
  const [selesai, setSelesai] = useState(false);

  const kelasRoot = `${styles.root} ${pixelFont.className}`;

  if (total === 0) {
    return (
      <div className={kelasRoot}>
        <div className={`${styles.kotak} ${styles.ringkasan}`}>
          <p>Belum ada soal untuk latihan ini.</p>
          <button className={styles.tombol} onClick={onKeluar}>
            &lt; Kembali ke Gym
          </button>
        </div>
      </div>
    );
  }

  const soalAktif = soal[indeks];
  const statusAktif: StatusSoal = status[soalAktif.id] ?? "belum";
  const sudahDijawab = statusAktif === "benar" || statusAktif === "salah";
  const pilihanAktif = pilihan[soalAktif.id];

  const terjawab = (s?: StatusSoal) => s === "benar" || s === "salah";

  function pindahKeBerikutnya(st: Record<string, StatusSoal>) {
    setTampilPetunjuk(false);
    // cari soal berikutnya yang belum dijawab (termasuk yang dilewati)
    for (let langkah = 1; langkah < total; langkah++) {
      const i = (indeks + langkah) % total;
      if (!terjawab(st[soal[i].id])) {
        setIndeks(i);
        return;
      }
    }
    // semua soal lain sudah dijawab
    if (terjawab(st[soalAktif.id])) setSelesai(true);
  }

  function pilihOpsi(idOpsi: string) {
    if (sudahDijawab) return;
    setPilihan((prev) => ({ ...prev, [soalAktif.id]: idOpsi }));
  }

  function jawab() {
    if (!pilihanAktif || sudahDijawab) return;
    const benar = pilihanAktif === soalAktif.jawabanBenar;
    setStatus((prev) => ({ ...prev, [soalAktif.id]: benar ? "benar" : "salah" }));
    setStreak((prev) => (benar ? prev + 1 : 0));
  }

  function lewati() {
    if (sudahDijawab) {
      pindahKeBerikutnya(status);
      return;
    }
    const stBaru: Record<string, StatusSoal> = { ...status, [soalAktif.id]: "dilewati" };
    setStatus(stBaru);
    pindahKeBerikutnya(stBaru);
  }

  function lompatKe(i: number) {
    setIndeks(i);
    setTampilPetunjuk(false);
  }

  function ulangi() {
    setIndeks(0);
    setPilihan({});
    setStatus({});
    setStreak(0);
    setTampilPetunjuk(false);
    setSelesai(false);
  }

  /* ---------- Layar ringkasan ---------- */

  if (selesai) {
    const jmlBenar = soal.filter((s) => status[s.id] === "benar").length;
    const jmlSalah = soal.filter((s) => status[s.id] === "salah").length;
    const jmlLewat = total - jmlBenar - jmlSalah;
    const nilai = Math.round((jmlBenar / total) * 100);

    return (
      <div className={kelasRoot}>
        <div className={`${styles.kotak} ${styles.ringkasan}`}>
          <div className={styles.ringkasanJudul}>Latihan selesai!</div>
          <div className={styles.nilai}>{nilai}</div>
          <div className={styles.statistik}>
            <div className={`${styles.kotakKecil} ${styles.bgHijau}`}>
              Benar <b>{jmlBenar}</b>
            </div>
            <div className={`${styles.kotakKecil} ${styles.bgMerah}`}>
              Salah <b>{jmlSalah}</b>
            </div>
            <div className={`${styles.kotakKecil} ${styles.bgAbu}`}>
              Lewat <b>{jmlLewat}</b>
            </div>
          </div>
          <Panda />
          <p className={styles.pesan}>
            {nilai >= 80
              ? "Keren banget! Pertahankan ya!"
              : nilai >= 50
                ? "Lumayan! Cek lagi soal yang salah, ya."
                : "Gapapa, latihan lagi pasti makin jago!"}
          </p>
          <div className={styles.aksiRingkasan}>
            <button className={styles.tombol} onClick={onKeluar}>
              &lt; Gym
            </button>
            <button className={`${styles.tombol} ${styles.tombolUtama}`} onClick={ulangi}>
              Ulangi &gt;
            </button>
          </div>
        </div>
      </div>
    );
  }

  /* ---------- Pesan maskot ---------- */

  let pesanMaskot = "Pelan-pelan, baca soalnya dulu ya!";
  if (tampilPetunjuk) {
    pesanMaskot = soalAktif.petunjuk ?? "Soal ini belum ada petunjuknya. Coba baca pelan-pelan lagi ya!";
  } else if (statusAktif === "benar") {
    pesanMaskot = streak >= 3 ? `Streak ${streak}! Lanjutkan!` : "Mantap, jawabanmu benar!";
  } else if (statusAktif === "salah") {
    pesanMaskot = "Belum tepat. Cek pembahasannya, ya!";
  } else if (pilihanAktif) {
    pesanMaskot = "Yakin? Kalau sudah, tekan JAWAB.";
  }

  /* ---------- Tampilan latihan ---------- */

  return (
    <div className={kelasRoot}>
      {/* Header */}
      <header className={styles.header}>
        <div className={styles.headerKiri}>
          <button className={styles.tombol} onClick={onKeluar}>
            &lt; Gym
          </button>
          <h1 className={`${styles.kotak} ${styles.judul}`}>{namaLatihan}</h1>
        </div>
        <div className={styles.headerKanan}>
          <span className={`${styles.kotak} ${styles.lencana}`}>Mode: {mode}</span>
          <span className={`${styles.kotak} ${styles.lencana}`}>Streak {streak}</span>
        </div>
      </header>

      <div className={styles.layout}>
        {/* Kolom kiri */}
        <main className={styles.kolomUtama}>
          <div className={styles.barisProgres}>
            <span className={`${styles.kotak} ${styles.chipSoal}`}>
              Soal {indeks + 1} dari {total}
            </span>
            <div className={styles.bar}>
              <div
                className={styles.barIsi}
                style={{ width: `${((indeks + 1) / total) * 100}%` }}
              />
            </div>
          </div>

          <section className={`${styles.kotak} ${styles.kartuSoal}`}>
            <div className={styles.tags}>
              <span className={styles.tag}>{soalAktif.mataKuliah}</span>
              <span className={styles.tag}>{soalAktif.topik}</span>
              <span className={`${styles.tag} ${styles.tagKesulitan}`}>{soalAktif.kesulitan}</span>
            </div>
            <p className={styles.pertanyaan}>{soalAktif.pertanyaan}</p>
          </section>

          <div className={styles.daftarOpsi}>
            {soalAktif.opsi.map((o, i) => {
              const dipilih = pilihanAktif === o.id;
              const benar = o.id === soalAktif.jawabanBenar;

              let kelas = styles.opsi;
              let label: string | null = null;
              if (sudahDijawab) {
                if (benar) {
                  kelas += ` ${styles.opsiBenar}`;
                  label = dipilih ? "Benar" : "Jawaban benar";
                } else if (dipilih) {
                  kelas += ` ${styles.opsiSalah}`;
                  label = "Jawabanmu";
                }
              } else if (dipilih) {
                kelas += ` ${styles.opsiDipilih}`;
                label = "Dipilih";
              }

              return (
                <button
                  key={o.id}
                  className={kelas}
                  onClick={() => pilihOpsi(o.id)}
                  aria-pressed={dipilih}
                  disabled={sudahDijawab}
                >
                  <span className={styles.huruf}>{HURUF[i] ?? i + 1}</span>
                  <span className={styles.teksOpsi}>{o.teks}</span>
                  {label && <span className={styles.labelOpsi}>{label}</span>}
                </button>
              );
            })}
          </div>

          {sudahDijawab && soalAktif.pembahasan && (
            <div className={`${styles.kotak} ${styles.pembahasan}`}>
              <div className={styles.pembahasanJudul}>Pembahasan</div>
              <p>{soalAktif.pembahasan}</p>
            </div>
          )}

          <div className={styles.aksi}>
            <div className={styles.aksiKiri}>
              <button
                className={styles.tombol}
                onClick={() => setTampilPetunjuk((v) => !v)}
                disabled={sudahDijawab}
              >
                Petunjuk
              </button>
              <button className={styles.tombol} onClick={lewati}>
                {sudahDijawab ? "Berikutnya" : "Lewati"}
              </button>
            </div>
            {sudahDijawab ? (
              <button
                className={`${styles.tombol} ${styles.tombolUtama}`}
                onClick={() => pindahKeBerikutnya(status)}
              >
                Lanjut &gt;
              </button>
            ) : (
              <button
                className={`${styles.tombol} ${styles.tombolUtama}`}
                onClick={jawab}
                disabled={!pilihanAktif}
              >
                Jawab &gt;
              </button>
            )}
          </div>
        </main>

        {/* Kolom kanan */}
        <aside className={styles.kolomSamping}>
          <div className={`${styles.kotak} ${styles.panel}`}>
            <div className={styles.panelJudul}>Daftar soal</div>
            <div className={styles.grid}>
              {soal.map((s, i) => {
                const st = status[s.id] ?? "belum";
                const aktif = i === indeks;
                let kelas = styles.nomor;
                if (st === "benar") kelas += ` ${styles.bgHijau}`;
                else if (st === "salah") kelas += ` ${styles.bgMerah}`;
                else if (aktif) kelas += ` ${styles.bgKuning}`;
                else if (st === "dilewati") kelas += ` ${styles.bgAbu}`;
                if (aktif) kelas += ` ${styles.nomorAktif}`;
                return (
                  <button
                    key={s.id}
                    className={kelas}
                    onClick={() => lompatKe(i)}
                    aria-label={`Soal ${i + 1}`}
                    aria-current={aktif ? "step" : undefined}
                  >
                    {i + 1}
                  </button>
                );
              })}
            </div>
          </div>

          <div className={`${styles.kotak} ${styles.maskot}`}>
            <Panda />
            <p className={styles.pesan}>{pesanMaskot}</p>
          </div>
        </aside>
      </div>
    </div>
  );
}

/* ---------- Maskot panda pixel ---------- */

const PANDA = [
  "..KKK....KKK..",
  ".KKKKKKKKKKKK.",
  "..KWWWWWWWWK..",
  ".KWWWWWWWWWWK.",
  ".KWKKKWWKKKWK.",
  ".KWKWKWWKWKWK.",
  ".KWKKKWWKKKWK.",
  ".KPPWWKKWWPPK.",
  ".KWWWKWWKWWWK.",
  "..KWWWKKWWWK..",
  "...KKKKKKKK...",
];

const WARNA_PANDA: Record<string, string> = {
  K: "#1e1b2e",
  W: "#fffdf7",
  P: "#f7a1c4",
};

function Panda() {
  return (
    <svg
      className={styles.panda}
      viewBox={`0 0 ${PANDA[0].length} ${PANDA.length}`}
      shapeRendering="crispEdges"
      role="img"
      aria-label="Maskot panda"
    >
      {PANDA.flatMap((baris, y) =>
        baris.split("").map((c, x) =>
          c === "." ? null : (
            <rect key={`${x}-${y}`} x={x} y={y} width={1} height={1} fill={WARNA_PANDA[c]} />
          ),
        ),
      )}
    </svg>
  );
}
