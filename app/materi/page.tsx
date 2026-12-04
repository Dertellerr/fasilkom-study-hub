import type { Metadata } from "next";
import SubPage from "../components/SubPage";
import { COLOR } from "../data";
import MateriBrowser from "./MateriBrowser";

export const metadata: Metadata = { title: "Materi Dosen / Asdos · STucil" };

export default function MateriPage() {
  return (
    <SubPage title="MATERI DOSEN / ASDOS" color={COLOR.orange}>
      <MateriBrowser />
    </SubPage>
  );
}
