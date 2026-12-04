import type { Metadata } from "next";
import SubPage from "../components/SubPage";
import { COLOR } from "../data";
import KalenderWeek from "./KalenderWeek";

export const metadata: Metadata = { title: "Kalender Matkul · STucil" };

export default function KalenderPage() {
  return (
    <SubPage title="KALENDER MATKUL" color={COLOR.orange}>
      <KalenderWeek />
    </SubPage>
  );
}
