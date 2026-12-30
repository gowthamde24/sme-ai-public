import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";

import "@/design/v9.css";

import { JsonLd, faqLd } from "@/components/v2/site/JsonLd";
import { V9Ftr, V9Hdr } from "@/components/v2/site/v9/generated";
import { SiteRoot } from "@/components/v2/SiteRoot";
import { BRAND_NAME } from "@/design/brand";
import { THEME_COOKIE, readTheme } from "@/i18n/preferences";
import { siteT } from "@/i18n/site";
import { QUESTIONS, fullAnswer, groupsWithQuestions, questionBySlug, questionPath, type Question } from "@/lib/questions/questions";
import { questionsPages } from "@/lib/screens/flag";
import { requestIndexable } from "@/lib/seo/index-rule";
import { PUBLIC_URL } from "@/lib/seo/site";

/**
 * The public questions and answers (owner, 15 Dec 2026): /questions (the groups, each with its questions) and /questions/<slug> (the short answer first, then the details, related questions
 * and one link into the product). English only for now. Plain server pages; schema.org FAQ data on each question page holds exactly the answer shown. A plain 404 unless QUESTIONS_PAGES=1.
 */
const HUB = "/questions";
const HUB_TITLE = `Questions and answers · ${BRAND_NAME}`;
const HUB_LINE = `Short, plain answers about ${BRAND_NAME}: prices, your data, getting help and more. Each answer starts with the short version.`;

export async function questionsMetadata(slug: string | null): Promise<Metadata> {
  if (!questionsPages()) return {};
  const q = slug ? questionBySlug(slug) : null;
  if (slug && !q) return {};
  const title = q ? `${q.q} · ${BRAND_NAME}` : HUB_TITLE;
  const description = q ? q.short : HUB_LINE;
  const path = q ? questionPath(q.slug) : HUB;
  const index = await requestIndexable();
  return {
    title,
    description,
    alternates: { canonical: path },
    robots: index ? { index: true, follow: true } : { index: false, follow: false },
    openGraph: { type: "article", siteName: BRAND_NAME, title, description, url: path, locale: "en_IN" },
  };
}

const themeNow = async () => readTheme((await cookies()).get(THEME_COOKIE)?.value);

function Frame({ children, page, theme }: { children: React.ReactNode; page: string; theme: Awaited<ReturnType<typeof themeNow>> }) {
  const t = siteT("en");
  return (
    <SiteRoot theme={theme} lang="en" site className="min-h-screen">
      <div id="top" data-screen="landing" data-page={page}>
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-charcoal focus:px-4 focus:py-3 focus:text-on-charcoal">
          {t("skip")}
        </a>
        <div className="v9" data-part={page}>
          <V9Hdr t={t} lang="en" hrefs={{ en: HUB }} home="/" />
          <main id="main" className="sec sec-white">
            <div className="wrap">{children}</div>
          </main>
          <V9Ftr t={t} lang="en" home="/" />
        </div>
      </div>
    </SiteRoot>
  );
}

const crumbs = (items: { name: string; path: string }[]) => ({
  "@context": "https://schema.org",
  "@type": "BreadcrumbList",
  itemListElement: items.map((c, i) => ({ "@type": "ListItem", position: i + 1, name: c.name, item: PUBLIC_URL + c.path })),
});

export async function QuestionsHub() {
  if (!questionsPages()) notFound();
  const groups = groupsWithQuestions();
  return (
    <Frame page="questions" theme={await themeNow()}>
      <h1>Questions and answers</h1>
      <p className="hero-sub">{HUB_LINE}</p>
      {groups.map(({ group, questions }) => (
        <section key={group.id} aria-labelledby={`g-${group.id}`} data-group={group.id} className="mt-10">
          <h2 id={`g-${group.id}`}>{group.title}</h2>
          <p className="text-muted">{group.line}</p>
          <ul className="mt-3 flex flex-col gap-2">
            {questions.map((q) => (
              <li key={q.slug}>
                <Link href={questionPath(q.slug)} className="font-semibold underline underline-offset-4">
                  {q.q}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
      <JsonLd data={crumbs([{ name: "Questions and answers", path: HUB }])} />
    </Frame>
  );
}

export async function QuestionScreen({ slug }: { slug: string }) {
  if (!questionsPages()) notFound();
  const q = questionBySlug(slug);
  if (!q) notFound();
  const group = QUESTIONS.groups.find((g) => g.id === q.group)!;
  const related = q.related.map(questionBySlug).filter((r): r is Question => r !== null);
  return (
    <Frame page="question" theme={await themeNow()}>
      <nav aria-label="Breadcrumb" className="text-sm text-muted">
        <Link href={HUB} className="underline underline-offset-4">Questions and answers</Link> › {group.title}
      </nav>
      <article data-question={q.slug} className="mt-4">
        <h1>{q.q}</h1>
        <p className="hero-sub" data-part="short-answer">{q.short}</p>
        {q.details.map((d, i) => (
          <p key={i}>{d}</p>
        ))}
        <p className="mt-6">
          <Link href={q.link.href} className="btn-primary" data-part="product-link">
            {q.link.label}
          </Link>
        </p>
      </article>
      {related.length > 0 ? (
        <section aria-labelledby="related" className="mt-10">
          <h2 id="related">Related questions</h2>
          <ul className="mt-3 flex flex-col gap-2">
            {related.map((r) => (
              <li key={r.slug}>
                <Link href={questionPath(r.slug)} className="font-semibold underline underline-offset-4">{r.q}</Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <JsonLd data={faqLd([{ q: q.q, a: fullAnswer(q) }])} />
      <JsonLd data={crumbs([{ name: "Questions and answers", path: HUB }, { name: q.q, path: questionPath(q.slug) }])} />
    </Frame>
  );
}
