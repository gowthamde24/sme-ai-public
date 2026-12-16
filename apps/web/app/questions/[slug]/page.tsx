import type { Metadata } from "next";

import { QuestionScreen, questionsMetadata } from "@/components/v2/site/questions/QuestionsScreens";

type Props = { params: Promise<{ slug: string }> };
export const dynamic = "force-dynamic";
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return questionsMetadata((await params).slug);
}
export default async function QuestionRoute({ params }: Props) {
  return <QuestionScreen slug={(await params).slug} />;
}
