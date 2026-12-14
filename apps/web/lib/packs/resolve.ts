import { enabledFeatures } from "@/lib/screens/features";
import { reviewedOnly } from "@/i18n/strings";
import { reviewedPackLabels } from "./reviewed-labels";
import type { PackFrame } from "@/components/v2/app/nav";

import { textIn } from "./text";
import type { WorkspacePack } from "./types";

/**
 * The words the default pack's DATA still carries for two tabs the app renamed on 15 Nov (J38/J39: the tab "Catalogue" is now "Products" (Telugu: ప్రొడక్ట్స్), "Prices and products" is now "Price lists" (Telugu: ధరల లిస్ట్)). The pack
 * data is a database copy of packages/packs (a pack-version migration, C1's lane); until its next version carries the new words, these OLD words of the pack are NOT words of its own, so the app's new word shows. Kannada and
 * Hindi are untouched (their live words did not change). Drop this when the textiles pack is re-versioned with the new words.
 */
export const RENAMED_BEFORE: Readonly<Record<string, Readonly<Record<string, string>>>> = {
  "nav.item.sarees": { en: "Catalogue", te: "క్యాటలాగ్" },
  "nav.item.catalogue": { en: "Prices and products", te: "ధరలు, ప్రొడక్ట్స్" },
  // the owner's unified Telugu word for a quote is కొటేషన్ (19 Nov); a synced pack file is never edited, so its old Telugu word yields to the dictionary's (en is empty on purpose: the English never matches)
  "agent.quote_writer": { en: "", te: "కోట్ రైటర్" },
  // the owner's one name for each of these two pages (9 Dec 2026: Conversations, Performance). A synced pack file is never edited, so its old words yield to the dictionary's
  "nav.item.chats": { en: "Customer chats", te: "కస్టమర్ చాట్‌లు", hi: "कस्टमर चैट", kn: "ಕಸ್ಟಮರ್ ಚಾಟ್‌ಗಳು" },
  "nav.item.report": { en: "This week", te: "ఈ వారం", hi: "इस हफ़्ते", kn: "ಈ ವಾರ" },
  // Kannada plurals of English words are the English plural in Kannada letters (owner, 14 Dec 2026: ಲೀಡ್ಸ್, not ಲೀಡ್‌ಗಳು). A synced pack file is never edited, so its old Kannada yields to the dictionary's (en empty: never matches)
  "nav.item.leads": { en: "", kn: "ಲೀಡ್\u200cಗಳು" },
  "nav.item.quotes": { en: "", kn: "ಕೊಟೇಶನ್\u200cಗಳು" },
  "nav.item.orders": { en: "", kn: "ಆರ್ಡರ್\u200cಗಳು" },
  "nav.item.retailers": { en: "", kn: "ರಿಟೇಲರ್\u200cಗಳನ್ನು ಹುಡುಕಿ" },
  "nav.item.integrations": { en: "", kn: "ಇಂಟಿಗ್ರೇಷನ್\u200cಗಳು" },
};

/** The words a pack changes, as a flat key -> text record in one language (the pack's own keys; English fills any key the language lacks). */
export function packWords(pack: Pick<WorkspacePack, "labels">, lang: string): Record<string, string> {
  // REVIEWED_TRANSLATIONS_ONLY: the pack file's own Telugu, Hindi and Kannada are not reviewed, and its English would hide a reviewed word of the store: in those languages only the labels the owner approved (i18n/review/pack-labels-reviewed.json), for keys this pack defines in that language
  if (lang !== "en" && reviewedOnly()) {
    const own = pack.labels[lang] ?? {};
    return Object.fromEntries(Object.entries(reviewedPackLabels(lang)).filter(([k]) => k in own));
  }
  const out: Record<string, string> = { ...pack.labels.en };
  for (const [key, text] of Object.entries(pack.labels[lang] ?? {})) out[key] = text;
  for (const [key, old] of Object.entries(RENAMED_BEFORE)) if (out[key] === old[lang] || (pack.labels[lang]?.[key] === undefined && out[key] === old.en)) delete out[key];
  return out;
}

/** `words` with the pack's own words on top: only for keys the page already has (a pack changes words, it does not add screens' text). The same object comes back when nothing changes. */
export function withPackWords<T extends Record<string, string>>(words: T, pack: Pick<WorkspacePack, "labels">, lang: string): T {
  const own = packWords(pack, lang);
  const hits = Object.keys(own).filter((k) => k in words && own[k] !== words[k]);
  if (hits.length === 0) return words;
  const out: Record<string, string> = { ...words };
  for (const k of hits) out[k] = own[k];
  return out as T;
}

/** A translator `t(key)` with the pack's words on top (for the screens that take a function). */
export function withPackT<F extends (key: never, vars?: never) => string>(t: F, pack: Pick<WorkspacePack, "labels">, lang: string): F {
  const own = packWords(pack, lang);
  if (Object.keys(own).length === 0) return t;
  return (((key: never, vars?: never) => (typeof key === "string" && key in own && !vars ? own[key] : t(key, vars))) as unknown) as F;
}

/**
 * The layout of the phone's bottom bar of a business type (job CU): a PACK SETTING, read from the pack's `core_tab`. A pack whose core tab is the quotes keeps the bar the product always had (the saree shop: Today, Leads, Quotes, Visits,
 * Office); a pack whose core tab is another one (Orders & deliveries, Fees) gets the blueprint's bar: Today, Inbox, its core tab, Contacts, then More. The pack files do not carry a bar field of their own yet (a new field would change
 * their hash, which the database copies: a pack-version job); until then the core tab decides. No business type is named here.
 */
export function phoneBar(pack: Pick<WorkspacePack, "coreTab">): "classic" | "core" {
  return pack.coreTab === "quotes" ? "classic" : "core";
}

/** What the menu needs (a plain object for the client): the modules that are on, the core tab and only the `nav.` words and the core tab's word (the rest travel with the page that uses them). */
export function packFrame(pack: WorkspacePack, lang: string): PackFrame {
  const features = enabledFeatures();
  const labels = Object.fromEntries(Object.entries(packWords(pack, lang)).filter(([k]) => k.startsWith("nav.") || k === "pack.core_tab"));
  // "lead_desk": Lead Desk is the one list of leads, so the first Leads screen is a Customers tab only without it (nav.ts, `unlessModule`)
  return { name: textIn(pack.names, lang), accent: pack.accent, validated: pack.validated, coreTab: pack.coreTab, modules: features.includes("leads") ? [...pack.modules, "lead_desk"] : pack.modules, labels, bar: phoneBar(pack), features };
}
