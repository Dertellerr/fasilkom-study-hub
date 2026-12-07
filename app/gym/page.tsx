import type { Metadata } from "next";
import SubPage from "../components/SubPage";
import { COLOR, GYM_SETS, SOURCES } from "../data";
import GymBoard, { type GymCard } from "./GymBoard";
import GymSummary from "./GymSummary";
import { QUESTION_BANK } from "./questions";

export const metadata: Metadata = { title: "Soal / Gym · STucil" };

// Set bawaan: soalnya diambil dari Source Terdahulu yang terkait.
// Statistik minggu ini dari database akun (GymSummary); kartu set di GymBoard.
const SETS: GymCard[] = GYM_SETS.map((g) => ({
  slug: g.slug,
  matkul: g.matkul,
  title: g.title,
  sub: g.sub,
  level: g.level,
  sourceId: String(g.sourceId),
  sourceTitle: SOURCES.find((s) => s.id === g.sourceId)?.title ?? "",
  total: QUESTION_BANK[g.slug]?.length ?? 0,
}));

export default function GymPage() {
  return (
    <SubPage title="SOAL / GYM" color={COLOR.peach}>
      <GymSummary />
      <GymBoard sets={SETS} />
    </SubPage>
  );
}
