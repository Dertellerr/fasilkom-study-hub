import type { Metadata } from "next";
import SubPage from "../components/SubPage";
import { COLOR } from "../data";
import KalenderWeek from "./KalenderWeek";

export const metadata: Metadata = { title: "Jadwal Kuliah · STucil" };

export default function KalenderPage() {
  return (
    <SubPage title="JADWAL KULIAH" color={COLOR.orange}>
      <KalenderWeek />
    </SubPage>
  );
}
