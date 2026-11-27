import { Card } from "../Card";
import { makeT, type Words } from "../words";

const ROWS = [1, 2, 3, 4, 5] as const;

/** "What calls cost" (owner, IA step 2): our rules in five plain lines, the same everywhere in the app. Server markup; the words are the `cr.cost.` keys. */
export function CallCosts({ words }: { words: Words }) {
  const t = makeT(words);
  return (
    <Card aria-labelledby="cr-cost" headingId="cr-cost" title={t("cr.cost.title")} data-part="call-costs">
      <ul className="m-0 flex list-none flex-col border-t border-line p-0">
        {ROWS.map((n) => (
          <li key={n} data-row={n} className="border-b border-line py-3 text-[16px] font-semibold text-ink">
            {t(`cr.cost.${n}`)}
          </li>
        ))}
      </ul>
    </Card>
  );
}
