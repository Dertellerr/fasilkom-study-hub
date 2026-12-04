import type { Metadata } from "next";
import SubPage from "../components/SubPage";
import { COLOR } from "../data";
import CatatanBoard from "./CatatanBoard";

export const metadata: Metadata = { title: "Catatan Kuliah · STucil" };

export default function CatatanPage() {
  return (
    <SubPage title="CATATAN KULIAH" color={COLOR.tangerine}>
      <CatatanBoard />
    </SubPage>
  );
}
