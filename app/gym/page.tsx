import type { Metadata } from "next";
import SubPage from "../components/SubPage";
import { COLOR } from "../data";
import GymBoard from "./GymBoard";
import GymSummary from "./GymSummary";

export const metadata: Metadata = { title: "Soal / Gym · STucil" };

// Statistik minggu ini dari database akun (GymSummary). Kartu set soal
// (GymBoard) hanya berasal dari Source milik akun yang login.
export default function GymPage() {
  return (
    <SubPage title="SOAL / GYM" color={COLOR.peach}>
      <GymSummary />
      <GymBoard />
    </SubPage>
  );
}
