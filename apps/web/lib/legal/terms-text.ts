import type { LegalText } from "./types";

/**
 * The Terms of Use for LAUNCH (owner, 14 Dec 2026): pay per use from credits, 30 days' notice before we stop the service, unused paid credits refunded only if we stop the service or charge by mistake, and the data facts C1 checked
 * (~/Desktop/stack19-jobs/reports/legal-launch-drafts-14dec.md, section A). Plain and about one page (no lawyer before the first pilots). Names and e-mail addresses are {tokens} filled from lib/site/business.ts. This English text counts;
 * its translations are terms-text.{te,hi,kn}.ts and follow it sentence by sentence. The page opens with a short summary.
 * 29 Dec 2026, AWAITS THE OWNER, version 2026-12-30 (docs/releases/legal-version-2026-12-30.md): extra lines, automatic WhatsApp replies, Meta's own fees, what happens without credits (sections 1 and 2), and that customers' photos are not in the download (section 4).
 */
export const TERMS: LegalText = {
  title: "Terms of Use",
  intro: [
    "These are the terms for using {brand}, between you (the business that signs up) and Stack19, {business_description} (\"we\", \"us\"). By ticking the box when you sign up, you agree to them.",
  ],
  sections: [
    {
      id: "what",
      title: "1. What this is",
      blocks: [
        { p: "{brand} is an AI assistant for your business. You pay per use, from credits you add: call minutes, your business number, extra lines if you add them, and automatic WhatsApp replies after the free ones, at the prices on our pricing page. You do not need a card to sign up. You pay in rupees only when you add credits, and we show the price before you pay. The assistant is an AI: it reads your business's records to answer questions and to prepare drafts, and it works within your rules." },
      ],
    },
    {
      id: "pay",
      title: "2. What you pay for",
      blocks: [
        {
          ul: [
            "Calls: by the minute, counted in steps of 30 seconds. A call that is not answered costs nothing.",
            "Your business number: a monthly amount, taken from your credits. It comes with one line, so one call at a time. Each extra line you add is a further monthly amount, also taken from your credits. Real phone calls need a business number; we help you get one. The phone company has to approve your business first.",
            "Automatic WhatsApp replies (replies the assistant sends by itself): with a paid business number, a fixed number of them is free each month; each one after that is taken from your credits. Without a paid number, every one is taken from your credits. How many are free, and the price, are on our pricing page. Replies you write or approve yourself are free, and we take no credits for any other WhatsApp message. WhatsApp's own fees are not in our prices: your business pays them directly to Meta.",
            "Free credit (the free start, or a code we give you) is used first. It is never refunded and does not pay an earlier balance below zero.",
            "You can set a spending limit. When your credits run out, until you add more: the assistant makes no calls; an automatic reply that would cost credits is not sent, and the message waits for you; free automatic replies go on. Incoming calls are still answered for a short time, then they are no longer answered; what they cost is taken first from the credits you add next. An extra line stops a few days after its monthly amount could not be taken. Everything else keeps working.",
            "Prices are shown on our pricing page and in the app before you pay. If we change a price, we tell you first. Refunds work as written on our refund page.",
          ],
        },
      ],
    },
    {
      id: "who",
      title: "3. Who you may call and message",
      blocks: [
        { p: "Only people who asked to hear from you: they filled your form or ad, wrote or called you, or are your customers who agreed. No cold calls, no bought or scraped lists, no Lead Finder prospects, no promotions to people who never said yes. {brand} refuses an automatic call to a customer unless it has their recorded agreement to be phoned, and also either a written enquiry from them in the last 7 days (for an admission application, the last 3 months) or their consent registered with a consent registrar. Someone who says STOP in a message, or asks on a call not to be called again, is added to the do-not-contact list. You are still responsible for having their permission. If you have callers connected to a phone, use a number whose owner has agreed to it. By default every call starts by saying it is an AI assistant. It never claims to be a person, and says it is an AI when asked. {brand} does not store the sound of calls; what was said is kept as written text. The first chat message the assistant writes to a customer says it is an AI assistant; messages you write yourself, and WhatsApp templates, are your own words." },
      ],
    },
    {
      id: "data",
      title: "4. Your data",
      blocks: [
        {
          ul: [
            "It is yours. We use it only to run {brand} for you. We do not sell it.",
            "Our service providers handle it only for us. The list is in the Privacy notice.",
            "It is kept in India (Mumbai). A few providers (for example for speech, AI and e-mail) may handle a request outside India: the Privacy notice says which.",
            "You can download your data at any time and ask us to delete it. Photos your customers sent on WhatsApp are not part of the download; you see them in the chat for 90 days. We delete your workspace within {workspace_delete_days} days of your request, except what the law makes us keep.",
            "A workspace starts with example data only, until we open it for real customer details.",
            "Erasure: you can ask us to erase your data; we have built and tested the tool that does it.",
            "Hosting: your data is stored in India (Mumbai). A few providers handle a request outside India: in the United States our AI partner (the assistant's text), one of our voice partners (voice) and the partner that sends the app's e-mails; and Meta (WhatsApp, and the sign-up event if you tick that box). Our other voice partner, our phone service partner and Cashfree work in India.",
            // the DPDP review line ships after the owner signs the checklist (14 Dec 2026)
            "Backups: your data is backed up every day and backups are kept for 7 days.",
            "Phone-number registration documents (GST or Udyam) are given by you to our phone service partner. Stack19 does not keep the file. We only keep the registration number, its status and the type of document.",
          ],
        },
      ],
    },
    {
      id: "promise",
      title: "5. What we promise, and what we do not",
      blocks: [
        { p: "We aim for it to work well, but we cannot promise that it is always up, that a call connects, or that a lead buys. Calls and WhatsApp depend on the phone and WhatsApp companies. We answer support at {support} on working days." },
      ],
    },
    {
      id: "stopping",
      title: "6. Stopping",
      blocks: [
        { p: "You can leave any time; unused paid credits are not refunded, except if we stop the service or charge you by mistake. We can stop the service with {service_end_days} days' notice, and we keep your data available to download during that time. We can pause a business that breaks these terms or puts others at risk, and we say why." },
      ],
    },
    {
      id: "questions",
      title: "7. Questions",
      blocks: [
        { p: "Write to {hello}. Indian law applies. Complaints about data go to {proprietor} at {privacy_email}." },
      ],
    },
  ],
};
