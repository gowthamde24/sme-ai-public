import type { LegalText } from "./types";

/**
 * The Privacy notice, plain and short (owner decision 18 Nov 2026: no lawyer before the first pilots; a notice the owner can read in a few minutes: what we collect, why, who handles it, where it is stored, how long we keep it, how to delete it, how to stop messages).
 * Facts from C1 (~/Desktop/stack19-jobs/drafts/privacy-page-facts-for-c2.md). Where a fact is not settled (marked OPEN there) the text says "we are checking" and states nothing. This English text counts; its translations are privacy-text.{te,hi,kn}.ts (9 Dec 2026), and a change here must reach them. The {tokens} are the facts of lib/site/business.ts.
 */
export const PRIVACY: LegalText = {
  title: "Privacy notice",
  intro: [
    "This notice says in plain words what {brand} keeps about people, why, who helps us handle it, where it is stored, how long we keep it, and how you can have it deleted or stop messages.",
    "{brand} is provided by Stack19, {business_description} (\"we\", \"us\"). Write to {privacy_email} for anything in this notice, and to {security_email} to report a security problem.",
  ],
  sections: [
    {
      id: "collect",
      title: "1. What we collect, and why",
      blocks: [
        {
          table: {
            head: ["What", "Examples", "Why"],
            rows: [
              ["Your account", "Your name, e-mail address, password (kept only as a one-way hash), your role in a business, language and light or dark choice.", "To let you sign in and use the service."],
              ["Your business", "The business name, team members, type of business, opening times, quiet hours and sending settings.", "To run the service for the business."],
              ["Your customers", "Names, phone numbers, e-mail addresses, what they asked for; whether each person agreed to be contacted, and who said STOP.", "So the business can answer and follow up people who asked to hear from it. We handle this only for the business."],
              ["Messages and chats", "Messages drafted for or sent to customers, their status and history, who approved them; your chats with our AI assistant. Photos your customers send you on WhatsApp are saved so that your team can see them in the chat. We remove the location and other hidden details, keep the photos for 90 days, and delete them earlier if you delete the customer or the workspace. Our assistant does not look at them.", "To prepare, send and track messages; to answer you."],
              ["Calls", "When someone calls your business number and the assistant answers, we keep the words of the call as text, with its time, length and outcome, and the last three digits of the caller's number. If the caller asks for a person, a call back or a visit, we also keep their full number so that your business can call them back: the number kept for this is removed when you mark the request done, and in any case after 14 days. We also keep a caller's full number when we are not sure whether they asked not to be called, until your business has answered that question, and in any case for at most 14 days; until then we do not call that number automatically. We do the same when someone calls while every line is busy; that missed call stays in your call list, with its time and the last three digits. If a caller asks not to be called again, we add them to the do-not-contact list, which keeps a scrambled, one-way form of their number (never the number itself) and, when your business has no contact with that number, its last four digits, so that nobody contacts them again; that entry stays until the person asks to be removed. If the business uses our AI assistant to call people who enquired, we keep the words of the call as text, with its time, length, language and outcome. We do not store the sound of calls.", "So the business can read what was said."],
              ["Photos for a caller", "If your business has switched this on and a caller asks for photos, we send them on WhatsApp to the number they call from. We save that number, and that they asked for this, in your customer list.", "So the caller gets the photos they asked for."],
              ["Booking confirmations", "If this is on for your business, a customer who books gets the day, time and address on WhatsApp, only if they agreed to WhatsApp messages or have written to your business there. They can say STOP at any time.", "So the customer has the details of the booking."],
              ["Questions without an answer", "If this is on for your business, we keep the questions our assistant could not answer, in the customer's words. We leave out names and phone numbers as far as our system recognises them.", "So your business can answer once and the next customer gets the answer."],
              ["Connecting a caller to you", "If your business has switched this on and a caller asks for a person, our phone service partner connects the call to the mobile number you gave us. We keep that number for this.", "So the caller can talk to a person of your business."],
              ["Phone number documents", "Documents needed to register your business phone number are given by you to our phone service partner; Stack19 does not keep them. We keep only the application status.", "To register a business phone number for you."],
              ["Website visitors", "When you open our website or app, your connection goes through our website protection partner. It sees your internet address (IP) and technical details of your browser, to stop attacks and to check that a person sends a form. If you joined our waitlist before launch: your name, kind of business, city, phone number or e-mail, language, and whether you ticked the box for news (and the box for advert measurement, if you saw it). If you write to us: what you send.", "To reply and to keep the list you asked to join."],
              ["Records of use", "A security log of who did what in a workspace and when; counts of AI use; short-lived records of sign-in attempts.", "To keep the service safe and working."],
            ],
          },
        },
        { p: "We do not collect your contacts or address book or your precise location. Inside the app we use no advertising, tracking or analytics, and the app's cookies only keep you signed in and remember your language and theme. The one exception on our website is the advert measurement described next, and only if you tick its box." },
        { p: "Measuring our adverts. If you tick the ad-measurement box when you sign up (or did on our earlier early-access form), we tell Meta (Facebook and Instagram) that a sign-up happened, so that we can see which adverts work. We send your e-mail address and phone number only in a scrambled (hashed) form, which Meta can match to its own accounts, together with the address of the page, your browser's description and Meta's own identifiers for the advert you came from. We do not send your name, town or kind of business. With the box ticked, your browser also runs Meta's measurement script, which stores a cookie. Meta handles this under its own data policy. You do not need to tick the box to sign up. You can withdraw by writing to our privacy address; we cannot take back what was already sent." },
        { p: "When you press Connect with Facebook, Meta's sign-up window opens and Meta handles that step under its own terms; we load nothing from Meta before that." },
        { p: "When you connect your Facebook Page. You sign in with Facebook and choose a Page. We keep the Page's name and number, a scrambled form of your Facebook ID, and an access key stored in a protected key store. We use them only to receive the leads of that Page's own forms, on Facebook and Instagram, and the consent the person ticked. We never post and never change your ads. When you disconnect, we remove the key and the connection; leads you already received stay with your business until you delete them." },
      ],
    },
    {
      id: "ai",
      title: "2. Our assistant is an AI",
      blocks: [
        { p: "The assistant in {brand} is an AI. By default, every call it makes starts by saying so. It never claims to be a person, and says it is an AI when asked. The first chat message it writes to a customer says it comes from the business's AI assistant; later messages in that chat do not repeat it, and messages the business writes itself, and WhatsApp templates (the business's own approved words), do not carry it. It follows the business's own rules: it does not contact anyone who did not ask to hear from the business, and someone who says STOP is added to the do-not-contact list." },
      ],
    },
    {
      id: "share",
      title: "3. Who helps us handle it",
      blocks: [
        { p: "These partners handle personal data for us, only to run the service. We do not sell personal data. The list below is read from our service when you open this page, so it is always the list in use:" },
        { p: "You can ask us by e-mail at {privacy_email} which companies received your data, and we tell you. Some of our partners (such as AI, speech and e-mail) may handle a request outside India while it is being answered; the list says where each one is." },
      ],
    },
    {
      id: "where",
      title: "4. Where it is stored",
      blocks: [
        { p: "Your data is stored in India: the database, sign-in, files and app servers are with our hosting partners in Mumbai. Some of the partners in section 3 (such as AI, speech and e-mail) may handle a request outside India while it is being answered; the list says which." },
      ],
    },
    {
      id: "keep",
      title: "5. How long we keep it",
      blocks: [
        {
          ul: [
            "Your business's records, chats and call text: while the business uses {brand}. When the workspace is deleted, they are deleted with it.",
            "Photos your customers send: 90 days.",
            "Invoices and credit notes we have issued: kept, because tax law requires them. Deleting your data never changes an issued invoice: it keeps the billing name, address and GSTIN printed on it.",
            "We do not store the sound of calls, so we have no recording to keep.",
            "A caller's number kept for a call back: until you mark the request done, at most 14 days.",
            "A caller's number kept while we are not sure whether they asked not to be called: until your business answers, at most 14 days.",
            "If a caller books a visit or is sent photos, their number is saved in your customer list. It stays there until you delete it or the workspace is deleted.",
            "Questions our assistant could not answer: 90 days. If you answer one, the question and your answer become part of your notes, which stay until the workspace is deleted.",
            "The mobile number you gave us for connecting callers: until you change it or the workspace is deleted.",
            "The security log: {log_days} days. Waitlist sign-ups and complaints: 12 months.",
            "Phone number documents: not stored by us (section 1). We keep only the registration number, its status and the type of document.",
            "Business details from Google Maps in the Lead Finder: not more than a month.",
          ],
        },
      ],
    },
    {
      id: "rights",
      title: "6. Seeing, correcting and deleting data, and stopping messages",
      blocks: [
        {
          ul: [
            "To see, correct or delete data: a business can export and erase its own records in the app (Settings, then Privacy and data). To delete your account, see the page {domain}/data-deletion. A person whose details a business holds can ask the business, or write to us at {privacy_email}. We answer within {request_days} days.",
            "Say STOP in a message, or ask on a call not to be called again, and we add you to the do-not-contact list. If you are still contacted after that, write to {privacy_email}. If you ask by e-mail to {privacy_email}, we act on it within {withdrawal_hours} hours. A business can also mark a person as do-not-contact in the app.",
            "Consent is only what the person gave: the tick box on a form, or a yes the business recorded and how it was given. Nothing is assumed from a list. A person can withdraw it at any time, as in the line above.",
            "Complaints: write to {proprietor} at {privacy_email}. We answer within {grievance_days} days.",
          ],
        },
      ],
    },
    {
      id: "never",
      title: "7. What we never do",
      blocks: [
        { ul: ["Sell personal data.", "Call or message people who did not ask to be contacted.", "Call businesses found by the Lead Finder: you contact them yourself.", "Record calls."] },
        { p: "No service can promise perfect security. We keep data encrypted, limit who can see it, and tell the people affected if something goes wrong." },
      ],
    },
    {
      id: "contact",
      title: "8. Changes and contact",
      blocks: [
        { p: "If this notice changes in a way that matters, we tell signed-in users before it applies. Questions: {privacy_email}." },
      ],
    },
  ],
};
