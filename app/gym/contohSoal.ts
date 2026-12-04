import type { Soal } from "./LatihanGym";

// Contoh soal untuk mencoba tampilan. Nanti diganti dengan soal dari database / hasil impor JSON.
export const contohSoal: Soal[] = [
  {
    id: "ddp-001",
    mataKuliah: "DDP 1",
    topik: "Operator",
    kesulitan: "Mudah",
    pertanyaan: "Apa output dari kode Python berikut?\n\nprint(7 // 2)",
    opsi: [
      { id: "a", teks: "3.5" },
      { id: "b", teks: "4" },
      { id: "c", teks: "3" },
      { id: "d", teks: "1" },
    ],
    jawabanBenar: "c",
    petunjuk: "Operator // berbeda dengan operator /.",
    pembahasan:
      "Operator // adalah pembagian bulat (floor division). 7 / 2 = 3.5, lalu dibulatkan ke bawah menjadi 3. Nilai 1 adalah hasil 7 % 2 (sisa bagi).",
  },
  {
    id: "matdis-001",
    mataKuliah: "Matdis 1",
    topik: "Himpunan",
    kesulitan: "Mudah",
    pertanyaan: "Berapa banyak subset (himpunan bagian) dari himpunan A = {1, 2, 3, 4}?",
    opsi: [
      { id: "a", teks: "16" },
      { id: "b", teks: "8" },
      { id: "c", teks: "4" },
      { id: "d", teks: "24" },
    ],
    jawabanBenar: "a",
    petunjuk: "Setiap elemen punya dua kemungkinan: masuk atau tidak masuk subset.",
    pembahasan:
      "Himpunan dengan n elemen punya 2^n subset, termasuk himpunan kosong dan himpunan itu sendiri. Untuk n = 4, banyaknya 2^4 = 16.",
  },
  {
    id: "sda-001",
    mataKuliah: "SDA",
    topik: "Kompleksitas",
    kesulitan: "Sedang",
    pertanyaan:
      "Berapa kompleksitas waktu worst case dari binary search pada array terurut berisi n elemen?",
    opsi: [
      { id: "a", teks: "O(n)" },
      { id: "b", teks: "O(n log n)" },
      { id: "c", teks: "O(1)" },
      { id: "d", teks: "O(log n)" },
    ],
    jawabanBenar: "d",
    petunjuk: "Setiap langkah, ruang pencarian dibagi dua.",
    pembahasan:
      "Binary search membuang setengah ruang pencarian di setiap langkah, sehingga jumlah langkah maksimum sekitar log2(n). Jadi kompleksitasnya O(log n).",
  },
  {
    id: "matdis-002",
    mataKuliah: "Matdis 1",
    topik: "Logika Predikat",
    kesulitan: "Sedang",
    pertanyaan: "Manakah negasi dari pernyataan ∀x P(x)?",
    opsi: [
      { id: "a", teks: "∀x ¬P(x)" },
      { id: "b", teks: "∃x ¬P(x)" },
      { id: "c", teks: "∃x P(x)" },
      { id: "d", teks: "¬∃x ¬P(x)" },
    ],
    jawabanBenar: "b",
    petunjuk: "Saat dinegasikan, kuantor ∀ berubah menjadi kuantor lain.",
    pembahasan:
      "Berdasarkan hukum De Morgan untuk kuantor, ¬∀x P(x) ekuivalen dengan ∃x ¬P(x): tidak semua x memenuhi P berarti ada x yang tidak memenuhi P. Opsi ¬∃x ¬P(x) justru ekuivalen dengan pernyataan awal.",
  },
  {
    id: "pok-001",
    mataKuliah: "POK",
    topik: "Representasi Bilangan",
    kesulitan: "Sedang",
    pertanyaan: "Bagaimana representasi 8-bit two's complement dari bilangan -5?",
    opsi: [
      { id: "a", teks: "10000101" },
      { id: "b", teks: "11111010" },
      { id: "c", teks: "11111011" },
      { id: "d", teks: "00000101" },
    ],
    jawabanBenar: "c",
    petunjuk: "Balik semua bit dari +5, lalu tambahkan 1.",
    pembahasan:
      "+5 = 00000101. Balik semua bit menjadi 11111010 (ini one's complement), lalu tambah 1 menjadi 11111011. Opsi 10000101 adalah representasi sign-magnitude.",
  },
];
