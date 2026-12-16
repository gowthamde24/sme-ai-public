import type { Metadata } from "next";

import { QuestionsHub, questionsMetadata } from "@/components/v2/site/questions/QuestionsScreens";

export const dynamic = "force-dynamic";
export async function generateMetadata(): Promise<Metadata> {
  return questionsMetadata(null);
}
export default async function QuestionsRoute() {
  return <QuestionsHub />;
}
