// Bentuk soal Gym. Semua soal berasal dari Source milik akun (tersimpan di
// backend per akun, lihat app/lib/sources.ts); tidak ada bank soal bawaan.

export type Level = "MUDAH" | "MEDIUM" | "SULIT";

export type Question = {
  topic: string;
  level: Level;
  text: string;
  options: [string, string, string, string];
  answer: 0 | 1 | 2 | 3;
  hint: string;
  explanation: string;
};
