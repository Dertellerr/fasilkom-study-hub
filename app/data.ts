// Data contoh dari desain Figma. Nanti diganti dengan data dari backend.
// Data buatan pengguna (unggahan, progres, catatan) tersimpan lewat app/lib/store.ts.

export const COLOR = {
  peach: "#ffc099",
  apricot: "#ffb45c",
  orange: "#ffa15a",
  tangerine: "#ff9440",
  hot: "#ff6a13",
  paper: "#fff5eb",
  white: "#ffffff",
};

export type MatkulId =
  | "kalkulus1"
  | "psd"
  | "ddp1"
  | "matdis1"
  | "aljabar"
  | "fisika";

export const MATKUL: { id: MatkulId; label: string }[] = [
  { id: "kalkulus1", label: "KALKULUS 1" },
  { id: "psd", label: "PSD" },
  { id: "ddp1", label: "DDP 1" },
  { id: "matdis1", label: "MATDIS 1" },
  { id: "aljabar", label: "ALJABAR LINEAR" },
  { id: "fisika", label: "FISIKA DASAR" },
];

export const matkulLabel = (id: MatkulId) =>
  MATKUL.find((m) => m.id === id)?.label ?? id;

/* ---------- Source Terdahulu ---------- */

export type FileType = "PDF" | "DOCX" | "PPT" | "ZIP";

export const FILE_COLOR: Record<FileType, string> = {
  PDF: COLOR.peach,
  DOCX: COLOR.orange,
  PPT: COLOR.hot,
  ZIP: COLOR.apricot,
};

export type SourceItem = {
  id: number;
  origin: "perpus" | "kating";
  type: FileType;
  title: string;
  sub: string;
  matkul: MatkulId;
  access: "PUBLIK" | "PRIVAT";
  tag: string;
  /** Tanggal diunggah (teks tampilan). */
  date: string;
  /** Daftar isi materi. Isi lengkapnya menyusul (sekarang kerangka). */
  outline: string[];
};

export const SOURCES: SourceItem[] = [
  {
    id: 1,
    origin: "kating",
    type: "PDF",
    title: "Rangkuman UTS Kalkulus 1",
    sub: "Kalkulus 1 · dari kating",
    matkul: "kalkulus1",
    access: "PUBLIK",
    tag: "UTS",
    date: "14 Okt 2026",
    outline: ["Limit & Kekontinuan", "Turunan", "Aplikasi Turunan", "Integral Tak Tentu", "Integral Tentu", "Contoh Soal UTS"],
  },
  {
    id: 2,
    origin: "kating",
    type: "DOCX",
    title: "Rekap Soal UAS PSD",
    sub: "Pengantar Sistem Digital",
    matkul: "psd",
    access: "PUBLIK",
    tag: "UAS",
    date: "2 Des 2025",
    outline: ["Sistem Bilangan", "Aljabar Boolean", "Rangkaian Kombinasional", "Flip-Flop", "Register & Counter", "Pembahasan Soal"],
  },
  {
    id: 3,
    origin: "kating",
    type: "PDF",
    title: "Catatan DDP 1: Rekursi",
    sub: "Dasar-Dasar Pemrograman 1",
    matkul: "ddp1",
    access: "PRIVAT",
    tag: "CATATAN",
    date: "20 Okt 2026",
    outline: ["Apa itu Rekursi", "Base Case & Recursive Case", "Call Stack", "Rekursi pada List", "Rekursi vs Iterasi", "Latihan"],
  },
  {
    id: 4,
    origin: "kating",
    type: "PPT",
    title: "Kisi-kisi UTS Matdis",
    sub: "Matematika Diskrit 1",
    matkul: "matdis1",
    access: "PUBLIK",
    tag: "KISI-KISI",
    date: "7 Okt 2026",
    outline: ["Logika Proposisi", "Ekuivalensi Logika", "Logika Predikat", "Metode Pembuktian", "Himpunan", "Kisi-kisi Soal"],
  },
  {
    id: 5,
    origin: "kating",
    type: "PDF",
    title: "Contoh Laporan Praktikum",
    sub: "Praktikum DDP 1",
    matkul: "ddp1",
    access: "PUBLIK",
    tag: "LAPORAN",
    date: "30 Sep 2026",
    outline: ["Format Laporan", "Tujuan Praktikum", "Dasar Teori", "Langkah Kerja", "Hasil & Analisis", "Kesimpulan"],
  },
  {
    id: 6,
    origin: "kating",
    type: "ZIP",
    title: "Kumpulan Soal Tahun Lalu",
    sub: "Kalkulus 1 · 3 tahun terakhir",
    matkul: "kalkulus1",
    access: "PRIVAT",
    tag: "SOAL",
    date: "1 Okt 2026",
    outline: ["Soal UTS 2023", "Soal UTS 2024", "Soal UTS 2025", "Pola Soal yang Sering Keluar"],
  },
  // Contoh isi tab PERPUS (tidak ada di Figma).
  {
    id: 7,
    origin: "perpus",
    type: "PDF",
    title: "Buku Kalkulus Bab 5: Integral",
    sub: "Kalkulus 1 · koleksi perpus",
    matkul: "kalkulus1",
    access: "PUBLIK",
    tag: "BUKU",
    date: "5 Sep 2026",
    outline: ["Antiturunan", "Integral Tak Tentu", "Teknik Substitusi", "Integral Tentu", "Teorema Dasar Kalkulus", "Luas Daerah"],
  },
  {
    id: 8,
    origin: "perpus",
    type: "PDF",
    title: "Modul Praktikum PSD",
    sub: "Pengantar Sistem Digital",
    matkul: "psd",
    access: "PUBLIK",
    tag: "MODUL",
    date: "5 Sep 2026",
    outline: ["Gerbang Logika", "Rangkaian Kombinasional", "Flip-Flop", "Register", "Counter", "Tugas Praktikum"],
  },
  {
    id: 9,
    origin: "perpus",
    type: "PPT",
    title: "Slide Logika Proposisi",
    sub: "Matematika Diskrit 1",
    matkul: "matdis1",
    access: "PUBLIK",
    tag: "SLIDE",
    date: "9 Sep 2026",
    outline: ["Proposisi", "Operator Logika", "Tabel Kebenaran", "Implikasi & Biimplikasi", "Tautologi & Kontradiksi", "Latihan"],
  },
];

/* ---------- Materi Dosen / Asdos ---------- */

export type Role = "DOSEN" | "ASDOS";

export const MATERI: {
  matkul: string;
  items: { role: Role; text: string }[];
}[] = [
  "Kalkulus 1",
  "Pengantar Sistem Digital",
  "DDP 1",
  "Matematika Diskrit 1",
  "Aljabar Linear",
  "Fisika Dasar",
].map((matkul) => ({
  matkul,
  items: [
    { role: "DOSEN", text: "Pertemuan 7 · Slide" },
    { role: "DOSEN", text: "Pertemuan 7 · Rekaman" },
    { role: "ASDOS", text: "Latihan soal asistensi" },
  ],
}));

/* ---------- Soal / Gym ---------- */

// Setiap set soal diambil dari satu Source Terdahulu supaya relevan.

export const GYM_SETS = [
  {
    slug: "integral",
    sourceId: 7,
    matkul: "kalkulus1",
    title: "Latihan UTS: Integral",
    sub: "20 soal · 45 menit",
    level: "MEDIUM",
  },
  {
    slug: "register-counter",
    sourceId: 8,
    matkul: "psd",
    title: "Quiz Register & Counter",
    sub: "15 soal · 30 menit",
    level: "MUDAH",
  },
  {
    slug: "rekursi",
    sourceId: 3,
    matkul: "ddp1",
    title: "Try Out Rekursi",
    sub: "25 soal · 60 menit",
    level: "SULIT",
  },
  {
    slug: "logika",
    sourceId: 9,
    matkul: "matdis1",
    title: "Latihan Logika",
    sub: "10 soal · 20 menit",
    level: "MUDAH",
  },
] satisfies {
  /** Dipakai di alamat halaman latihan: /gym/<slug> */
  slug: string;
  /** Source Terdahulu asal soal-soal set ini. */
  sourceId: number;
  matkul: MatkulId;
  title: string;
  sub: string;
  level: string;
}[];

/* ---------- Tugas ---------- */

export type TaskStatus = "BELUM" | "PROSES" | "SELESAI";

export const TASK_COLUMNS: { id: TaskStatus; label: string; color: string }[] =
  [
    { id: "BELUM", label: "BELUM", color: COLOR.peach },
    { id: "PROSES", label: "PROSES", color: COLOR.apricot },
    { id: "SELESAI", label: "SELESAI", color: COLOR.tangerine },
  ];

export const TASKS: {
  id: number;
  matkul: MatkulId;
  title: string;
  sub: string;
  status: TaskStatus;
  chips: string[];
}[] = [
  {
    id: 1,
    matkul: "kalkulus1",
    title: "Tugas Individu 4",
    sub: "Integral tentu & aplikasinya",
    status: "BELUM",
    chips: ["H-3", "8 SOAL"],
  },
  {
    id: 2,
    matkul: "psd",
    title: "TM 7: Registers",
    sub: "Registers & register transfers",
    status: "BELUM",
    chips: ["H-5"],
  },
  {
    id: 3,
    matkul: "ddp1",
    title: "Tugas Pemrograman 2",
    sub: "Rekursi & list",
    status: "PROSES",
    chips: ["H-7", "50%"],
  },
  {
    id: 4,
    matkul: "matdis1",
    title: "Quiz Logika",
    sub: "Dikumpul tepat waktu",
    status: "SELESAI",
    chips: ["NILAI 95"],
  },
];

/* ---------- Catatan Kuliah ---------- */

export type NoteKind = "consider" | "question" | "paham" | "loss";

export const NOTE_COLUMNS: { id: NoteKind; label: string; color: string }[] = [
  { id: "consider", label: "CONSIDER", color: COLOR.orange },
  { id: "question", label: "QUESTION", color: COLOR.apricot },
  { id: "paham", label: "MATERI DIPAHAMI", color: COLOR.tangerine },
  { id: "loss", label: "MATERI LOSS", color: COLOR.peach },
];

export const PERTEMUAN = [1, 2, 3, 4, 5, 6, 7];

export const NOTES: {
  matkul: MatkulId;
  pertemuan: number;
  kind: NoteKind;
  text: string;
}[] = [
  {
    matkul: "kalkulus1",
    pertemuan: 7,
    kind: "consider",
    text: "Pertimbangkan belajar dari soal dulu baru teori",
  },
  {
    matkul: "kalkulus1",
    pertemuan: 7,
    kind: "consider",
    text: "Cek ulang rumus substitusi",
  },
  {
    matkul: "kalkulus1",
    pertemuan: 7,
    kind: "question",
    text: "Kenapa batas integral diganti saat substitusi?",
  },
  {
    matkul: "kalkulus1",
    pertemuan: 7,
    kind: "question",
    text: "Tanyakan ke asdos soal no. 4",
  },
  {
    matkul: "kalkulus1",
    pertemuan: 7,
    kind: "paham",
    text: "Integral tentu dasar",
  },
  {
    matkul: "kalkulus1",
    pertemuan: 7,
    kind: "paham",
    text: "Sifat linearitas integral",
  },
  {
    matkul: "kalkulus1",
    pertemuan: 7,
    kind: "loss",
    text: "Integral parsial",
  },
  {
    matkul: "kalkulus1",
    pertemuan: 7,
    kind: "loss",
    text: "Volume benda putar",
  },
];

/* ---------- Kalender Matkul ---------- */

export const SCHEDULE: {
  day: string;
  color: string;
  classes: { time: string; matkul: string; room: string }[];
}[] = [
  {
    day: "SENIN",
    color: COLOR.peach,
    classes: [
      { time: "08.00-09.40", matkul: "Kalkulus 1", room: "Ruang A.201" },
      { time: "13.00-14.40", matkul: "DDP 1", room: "Lab 1" },
    ],
  },
  {
    day: "SELASA",
    color: COLOR.apricot,
    classes: [{ time: "10.00-11.40", matkul: "PSD", room: "Ruang B.101" }],
  },
  {
    day: "RABU",
    color: COLOR.tangerine,
    classes: [
      { time: "08.00-09.40", matkul: "Matdis 1", room: "Ruang A.202" },
      { time: "13.00-14.40", matkul: "Fisika Dasar", room: "Ruang C.1" },
    ],
  },
  {
    day: "KAMIS",
    color: COLOR.orange,
    classes: [
      { time: "10.00-11.40", matkul: "Aljabar Linear", room: "Ruang B.102" },
    ],
  },
  {
    day: "JUMAT",
    color: COLOR.hot,
    classes: [
      { time: "08.00-09.40", matkul: "Kalkulus 1", room: "Ruang A.201" },
      { time: "10.00-11.40", matkul: "PSD", room: "Ruang B.101" },
    ],
  },
];
