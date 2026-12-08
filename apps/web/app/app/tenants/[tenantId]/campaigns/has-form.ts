/** Whether a campaign of this kind has a page to change it: an offer's form is switched with the offer screens. The "Change this campaign" button and the form page ask the same question, so the button never leads to "Not found". */
export const hasForm = (kind: string, offers: "off" | "on" | "mock"): boolean => kind !== "offer" || offers !== "off";
