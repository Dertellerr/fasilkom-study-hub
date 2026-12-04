import type { Metadata } from "next";
import SubPage from "../components/SubPage";
import { COLOR } from "../data";
import TugasBoard from "./TugasBoard";

export const metadata: Metadata = { title: "Tugas · STucil" };

export default function TugasPage() {
  return (
    <SubPage title="TUGAS" color={COLOR.hot}>
      <TugasBoard />
    </SubPage>
  );
}
