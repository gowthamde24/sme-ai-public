import { btnPrimary } from "@/components/v2/landing/ui";

/**
 * Class strings of the app screens in the v2 look (workspace redesign). Pages and forms take their classes from here, so Tailwind sees every class
 * (it scans components/v2) and a page file changes class names only. No legacy class name (`shell`, `card`, `hint`, `error`, `row`, `tap`, `badge` ...)
 * may appear in a v2 file: the source check of audit:leaks enforces it.
 */
/** The page's own <main>. */
/** Today in the design system v6 (the final design): up to 1560px wide, centred, and close to the top bar so the band and the first rows of Needs you are on the first screen of a laptop. */
export const pageMainToday = "mx-auto w-full max-w-[1560px] px-4 pb-28 pt-0 md:px-6 md:pb-6 md:pt-0";
/** the bottom space is kept on a computer too (planner, 28 Dec 2026, point (d)): the round assistant button floats over the bottom right corner, so the last button of a page must be able to scroll clear of it */
export const pageMain = "mx-auto w-full max-w-[1200px] px-4 pb-28 pt-6 md:px-8 md:pb-28 md:pt-6";
export const pageH1 = "mb-2 mt-3 font-display text-3xl font-bold leading-tight sm:text-4xl";
export const pageH2 = "mb-3 mt-8 font-display text-2xl font-bold leading-tight";
export const pageH3 = "mb-2 mt-5 font-display text-xl font-bold leading-tight";
export const bodyText = "mt-3 text-base";
export const mutedText = "mt-2 text-sm text-muted";
export const backLink = "inline-flex min-h-11 items-center gap-1 rounded-lg text-base font-semibold text-brand-text hover:underline";
export const link = "inline-flex min-h-11 items-center rounded-lg text-base font-semibold text-brand-text hover:underline";
export { quietButton } from "../quiet-button";
export const inlineLink = "font-semibold text-brand-text underline underline-offset-2 hover:no-underline";
export const surface = "rounded-xl border border-line bg-surface p-4 shadow-[var(--v2-shadow)] sm:p-5";
export const surfaceFlat = "rounded-xl border border-line bg-surface p-4 sm:p-5";
export const noteBox = "mt-4 rounded-lg border border-line bg-info-bg p-3 text-sm font-medium text-info-text";
export const warnBox = "mt-4 rounded-lg border border-amber-text bg-amber-bg p-3 text-sm font-medium text-amber-text";
export const alertBox = "mt-4 rounded-lg border border-red-text bg-red-bg p-3 font-medium text-red-text";
export const okBox = "mt-4 rounded-lg border border-green-text bg-green-bg p-3 font-medium text-green-text";
export const formStack = "flex flex-col gap-4";
export const fieldLabel = "mb-1.5 block text-sm font-semibold";
export const fieldInput = "min-h-12 w-full rounded-lg border border-edge bg-surface px-3 text-base text-ink focus:border-brand-edge";
export const fieldTextarea = `${fieldInput} py-2`;
export const fieldHelp = "mt-1.5 text-sm text-muted";
export const checkRow = "flex min-h-11 items-center gap-3 text-base";
export const checkBox = "size-6 shrink-0 accent-brand-text";
/** The main button of a screen. `write-ctl` is the mark a read-only workspace switches off (components/v2/app/readonly): a main button is a change, a send, an AI answer or a call. */
export const btnMain = `${btnPrimary} write-ctl disabled:opacity-60`;
export const btnQuiet =
  "inline-flex min-h-12 items-center justify-center rounded-lg border border-edge bg-surface px-4 text-base font-semibold text-ink hover:bg-surface-2 disabled:opacity-60";
export const stickyActions = "sticky bottom-20 z-10 mt-6 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface p-3 md:bottom-4";
export const pill = "inline-flex items-center rounded border px-2.5 py-0.5 text-sm font-semibold";
export const pillNeutral = `${pill} border-line bg-surface-2 text-muted`;
export const pillBrand = `${pill} border-brand-edge bg-brand-bg text-brand-text`;
export const pillGreen = `${pill} border-green-text bg-green-bg text-green-text`;
export const pillAmber = `${pill} border-amber-text bg-amber-bg text-amber-text`;
export const pillRed = `${pill} border-red-text bg-red-bg text-red-text`;
export const pillInfo = `${pill} border-info-text bg-info-bg text-info-text`;
// night 4 (Lead Desk): a lead row (name, then who has it) and a bar row of the lead report (label, bar, number); here so Tailwind sees the classes
export const leadRow = "grid gap-3 sm:grid-cols-[1fr_auto] sm:items-center";
export const barRow = "grid grid-cols-[minmax(6rem,9rem)_1fr_auto] items-center gap-2";
export const tableWrap = "mt-3 overflow-x-auto rounded-xl border border-line bg-surface";
export const table = "w-full border-collapse text-left text-base";
export const th = "border-b border-line bg-surface-2 px-3 py-2 text-sm font-semibold";
export const td = "border-b border-line px-3 py-2 align-top";
export const kvList = "mt-3 grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1.5 text-base [&>dt]:text-sm [&>dt]:font-semibold [&>dt]:text-muted [&>dd]:min-w-0 [&>dd]:break-words";
export const kvTerm = "text-sm font-semibold text-muted";
export const kvValue = "min-w-0 break-words";
export const plainText = "whitespace-pre-wrap [overflow-wrap:anywhere]";
export const listPlain = "mt-3 flex flex-col gap-3";
export const listItemCard = "rounded-xl border border-line bg-surface p-4";
export const tabRow = "mt-4 flex flex-wrap gap-2 border-b border-line pb-3";
export const tabLink = "inline-flex min-h-11 items-center rounded-lg px-3 text-base font-medium text-ink hover:bg-surface-2";
export const tabLinkOn = "bg-surface-2 font-semibold text-ink";
/** Tabs as the design-lab app draws them: a line under the row, the current tab marked with an orange line under its word. */
export const tabsBar = "mt-6 flex flex-wrap gap-x-1 border-b border-line";
export const tabsItem = "-mb-px inline-flex min-h-11 items-center border-b-2 px-4 text-base";
export const tabsItemIdle = "border-transparent font-medium text-muted hover:text-ink";
export const tabsItemOn = "border-brand-edge font-semibold text-brand-text";
/** A small grey line under a list entry. */
export const metaLine = "mt-1 block text-sm text-muted";
export const spaceTop = "mt-4";
export const formCard = "mt-4 flex max-w-xl flex-col gap-3 rounded-xl border border-line bg-surface p-4";
export const formTitle = "font-display text-lg font-bold";
export const eventItem = "rounded-xl border border-line bg-surface p-4";
export const listOrdered = "mt-3 flex flex-col gap-3";
export const leadLine = "mt-1 text-lg";
export const hintInline = "text-sm text-muted";
export const summaryLine = "inline-flex min-h-11 cursor-pointer items-center font-semibold text-brand-text";
export const detailsBox = "mt-3 rounded-lg border border-line bg-surface p-3";
export const rowWrap = "flex flex-wrap items-center gap-2";
export const rowBetween = "flex flex-wrap items-center justify-between gap-2";
export const fieldsetPlain = "flex flex-col gap-1 border-0 p-0";
export const fieldsetLine = "mt-3 flex flex-col gap-2 rounded-xl border border-line p-3";
export const legendText = "mb-1 text-base font-semibold";
export const radioRow = "flex min-h-11 items-center gap-3 text-base";
export const dlCompact = "mt-2 grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 text-base [&>dt]:text-sm [&>dt]:font-semibold [&>dt]:text-muted [&>dd]:min-w-0 [&>dd]:break-words";
export const quoteTextBox = "mt-3 max-h-96 overflow-auto whitespace-pre-wrap rounded-lg border border-line bg-surface-2 p-3 font-mono text-sm [overflow-wrap:anywhere]";
export const markClass = "rounded bg-amber-bg px-0.5 text-ink";
export const pageH4 = "mb-1 mt-4 font-display text-lg font-bold";
export const bulletList = "mt-2 list-disc pl-5";
export const lineGrid = "grid gap-3 sm:grid-cols-3";
export const fieldBlock = "flex flex-col";
export const formCardWide = "mt-4 flex max-w-2xl flex-col gap-3 rounded-xl border border-line bg-surface p-4";
export const bigText = "mt-1 text-lg";
export const noteBlock = "mt-4 rounded-lg border border-line bg-info-bg p-3 text-sm font-medium text-info-text";
export const formCol = "mt-4 flex flex-col gap-2";
export const formInline = "mt-2 flex flex-wrap items-center gap-2";
/** A table of records that stacks on a phone: each row becomes a block and each cell says what it is (its data-label). */
export const dataTable = "w-full border-collapse text-left text-base max-sm:block max-sm:[&_thead]:sr-only max-sm:[&>tbody]:block";
/** A column a phone does not need (the stacked card shows the main ones only): hidden below 640 px, shown as a normal cell above. */
export const dataThSecondary = "whitespace-nowrap bg-surface-2 px-3 py-2 text-sm font-semibold text-muted max-sm:hidden";
export const dataTdSecondary = "px-3 py-2 align-top max-sm:hidden";
export const dataTr = "border-b border-line max-sm:block max-sm:py-2";
export const dataThCol = "whitespace-nowrap bg-surface-2 px-3 py-2 text-sm font-semibold text-muted";
export const dataTd = "px-3 py-2 align-top max-sm:flex max-sm:justify-between max-sm:gap-4 max-sm:before:text-muted max-sm:before:content-[attr(data-label)]";
/** The edit form of a row sits in the row under it and shows only while that row's Edit control is open. A browser that cannot tell (no :has) shows every form. */
export const dataEditRow =
  "supports-[selector(:has(*))]:hidden supports-[selector(:has(*))]:[tr:has(details[open])+&]:table-row max-sm:supports-[selector(:has(*))]:[tr:has(details[open])+&]:block";
export const dataEditCell = "px-3 pb-5 pt-3 max-sm:block";
/** The item types table on a phone: one block per type, two columns (name across, then pairs), instead of one line per fact. */
export const dataTrGrid = "border-b border-line max-sm:grid max-sm:grid-cols-3 max-sm:gap-x-2 max-sm:py-2";
export const dataThRowWide = "px-3 py-2 text-left font-semibold max-sm:col-span-3";
export const dataTdStack = "px-3 py-2 align-top max-sm:flex max-sm:flex-col max-sm:min-w-0 max-sm:py-1 max-sm:before:text-sm max-sm:before:text-muted max-sm:before:content-[attr(data-label)]";
export const dataTdEditWide = "whitespace-nowrap px-3 py-2 align-top max-sm:col-span-3";
export const formGrid = "grid gap-x-4 gap-y-3 sm:grid-cols-2";
export const colSpanFull = "col-span-full";
export const codeInline = "rounded bg-surface-2 px-1.5 py-0.5 font-mono text-sm [overflow-wrap:anywhere]";
export const qrImage = "rounded-lg border border-line bg-white p-2";
export const rowLink = "inline-flex min-h-11 items-center rounded-lg font-semibold text-brand-text hover:underline";
export const cardGrid = "mt-3 grid items-start gap-4 [grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr))]";
export const cardBox = "rounded-xl border border-line bg-surface p-3 [overflow-wrap:anywhere]";
export const quoteBlock = "my-1 border-l-4 border-edge pl-3 [overflow-wrap:anywhere]";
export const warnBorder = "mt-4 text-base font-medium text-amber-text"; // (a warning is one orange sentence: no bar at its left, owner 24 Nov)
export const wrapAnywhere = "[overflow-wrap:anywhere]";
export const formsStack = "mt-3 flex flex-col gap-3";
export const inlineForm = "flex flex-wrap items-center gap-2";
export const selectInline = "min-h-12 rounded-lg border border-edge bg-surface px-3 text-base text-ink";
export const sectionBlock = "mt-6";
export const tabList = "mt-3 flex flex-wrap gap-4";
export const fieldMono = "min-h-12 w-full rounded-lg border border-edge bg-surface px-3 py-2 font-mono text-sm text-ink focus:border-brand-edge";
export const btnMainLink = btnMain;
export const cardBoxFull = "flex flex-col gap-3 rounded-xl border border-line bg-surface p-4 sm:p-5";
const pillLinkRoot = "inline-flex min-h-11 items-center rounded border px-3 text-sm font-semibold";
export const pillLinkBase = pillLinkRoot;
export const pillLinkGreen = `${pillLinkRoot} border-green-text bg-green-bg text-green-text`;
export const pillLinkGreenOn = `border-green-text bg-green-bg text-green-text`;
export const pillLinkInfo = `${pillLinkRoot} border-info-text bg-info-bg text-info-text`;
export const pillLinkQuiet = "border-line bg-surface-2 text-muted";
export const factorGrid = "mt-2 grid gap-2 text-sm [grid-template-columns:repeat(auto-fit,minmax(140px,1fr))]";
export const factorItem = "rounded-lg bg-surface-2 px-2 py-1.5";
export const btnGood = "inline-flex min-h-12 flex-1 items-center justify-center rounded-lg border border-edge bg-surface px-4 text-base font-semibold text-ink hover:bg-surface-2 disabled:opacity-60"; // neutral and outlined (owner, 25 Nov): Good, Maybe and Bad are told apart by their words, not by colour
export const btnMaybe = "inline-flex min-h-12 flex-1 items-center justify-center rounded-lg border border-edge bg-surface px-4 text-base font-semibold text-ink hover:bg-surface-2 disabled:opacity-60"; // neutral and outlined (owner, 25 Nov): Good, Maybe and Bad are told apart by their words, not by colour
export const btnBad = "inline-flex min-h-12 flex-1 items-center justify-center rounded-lg border border-edge bg-surface px-4 text-base font-semibold text-ink hover:bg-surface-2 disabled:opacity-60"; // neutral and outlined (owner, 25 Nov): Good, Maybe and Bad are told apart by their words, not by colour
/** A row of right-aligned figures (an order's total and received), a right-aligned cell, a right-aligned line. */
export const figureRow = "flex gap-6 text-right";
export const cellRight = "text-right";
/** An integration card, its round icon box and its small status badge. */
export const tileCard = "flex flex-col rounded-xl border border-line bg-surface p-5 shadow-[var(--v2-shadow)]";
export const tileIcon = "grid size-11 place-items-center rounded-lg bg-surface-2 text-muted";
export const tileBadge = "rounded-md border px-2 py-0.5 text-sm font-semibold";
export const tileGrid = "mt-6 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3";
/** One row of the members list, and a value that may be a long address (the URL name). */
export const memberRow = "flex min-h-12 items-center justify-between gap-3 border-b border-line py-2 last:border-b-0";
export const breakAll = "break-all font-semibold";
export const youMark = "ml-2 text-sm font-normal text-muted";

/** The line under a page's title (the lead's city and status). */
export const pageSub = "-mt-1 text-base text-muted";
/** A folded part of a page ("I sent a message myself"): a card whose summary is a 48 px line. */
export const foldCard = "mt-8 rounded-xl border border-line bg-surface";
export const foldSummary = "flex min-h-12 cursor-pointer items-center px-4 text-base font-semibold text-brand-text";
export const foldBody = "px-4 pb-4";
/** The not-found page: one centred column with the owl, a sentence and one way out. */
export const notFoundMain = "mx-auto flex min-h-dvh w-full max-w-md flex-col items-center justify-center gap-4 px-6 py-10 text-center";
export const notFoundRoot = "min-h-dvh bg-bg text-ink";
export const notFoundTitle = "font-display text-3xl font-semibold";
export const notFoundBack = "inline-flex min-h-12 items-center justify-center rounded-md border border-brand-edge bg-brand px-6 text-base font-bold text-on-brand hover:brightness-95";
export const notFoundOwl = "size-24";

/** Phone numbers: the page in its full width, numbers on the left, lines and WhatsApp on the right, what matters only for outgoing calls under the numbers. */
export const numbersColumns = "mt-5 grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,1fr)_360px] lg:grid-rows-[auto_1fr] lg:gap-x-6";
export const numbersFoot = "min-w-0 [&>section]:py-2! lg:col-start-1";
