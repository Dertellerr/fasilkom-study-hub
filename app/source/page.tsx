import type { Metadata } from "next";
import SubPage from "../components/SubPage";
import { COLOR } from "../data";
import SourceBrowser from "./SourceBrowser";

export const metadata: Metadata = { title: "Source Terdahulu · STucil" };

export default function SourcePage() {
  return (
    <SubPage title="SOURCE TERDAHULU" color={COLOR.apricot}>
      <SourceBrowser />
    </SubPage>
  );
}
