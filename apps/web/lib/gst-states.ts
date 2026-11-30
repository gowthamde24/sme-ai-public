/**
 * The GST state codes and their names, as the API has them (services/ai-api/app/gstin.py): the choices of "State" in Business billing details. Official names, shown as they are in every language.
 * Not offered: 25 and 28 (codes of before a merger and a split) and 99 (Centre Jurisdiction, not an address). 97 "Other Territory" stays, last.
 */
const ALL: readonly (readonly [string, string])[] = [
  ["01", "Jammu and Kashmir"],
  ["02", "Himachal Pradesh"],
  ["03", "Punjab"],
  ["04", "Chandigarh"],
  ["05", "Uttarakhand"],
  ["06", "Haryana"],
  ["07", "Delhi"],
  ["08", "Rajasthan"],
  ["09", "Uttar Pradesh"],
  ["10", "Bihar"],
  ["11", "Sikkim"],
  ["12", "Arunachal Pradesh"],
  ["13", "Nagaland"],
  ["14", "Manipur"],
  ["15", "Mizoram"],
  ["16", "Tripura"],
  ["17", "Meghalaya"],
  ["18", "Assam"],
  ["19", "West Bengal"],
  ["20", "Jharkhand"],
  ["21", "Odisha"],
  ["22", "Chhattisgarh"],
  ["23", "Madhya Pradesh"],
  ["24", "Gujarat"],
  ["25", "Daman and Diu"],
  ["26", "Dadra and Nagar Haveli and Daman and Diu"],
  ["27", "Maharashtra"],
  ["28", "Andhra Pradesh (before 2014)"],
  ["29", "Karnataka"],
  ["30", "Goa"],
  ["31", "Lakshadweep"],
  ["32", "Kerala"],
  ["33", "Tamil Nadu"],
  ["34", "Puducherry"],
  ["35", "Andaman and Nicobar Islands"],
  ["36", "Telangana"],
  ["37", "Andhra Pradesh"],
  ["38", "Ladakh"],
  ["97", "Other Territory"],
  ["99", "Centre Jurisdiction"],
];
const NOT_OFFERED = new Set(["25", "28", "99"]);
export const GST_STATES: readonly { code: string; name: string }[] = ALL.filter(([code]) => !NOT_OFFERED.has(code))
  .map(([code, name]) => ({ code, name }))
  .sort((a, b) => (a.code === "97" ? 1 : b.code === "97" ? -1 : a.name.localeCompare(b.name)));
export const isGstStateCode = (v: unknown): v is string => typeof v === "string" && ALL.some(([code]) => code === v);
