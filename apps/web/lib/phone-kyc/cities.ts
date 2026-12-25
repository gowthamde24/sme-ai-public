/**
 * The city of the verification form as a pick list (owner, 25 Dec 2026: "Dharmavaram" was refused and a person cannot know what to type). VoiceLink accepts a city only from its own list per state and offers no way to read
 * that list (reports/voicelink-kyc-probe-25nov.md: "Anantapur" refused, "Ananthapuramu" accepted). So the list is: the names the PIN directory gives (its district first, spelled as VoiceLink is known to want it), then the state's
 * districts with today's official spellings and, for a district renamed or split since 2014, its old parent name too (VoiceLink's list may be older). No claim that every name is accepted: that cannot be checked.
 * Districts only for Andhra Pradesh, Telangana and Karnataka (research of 25 Dec 2026 from igod.gov.in and the state portals; "Bengaluru North" for Bengaluru Rural is not notified yet and kept as an old/other name).
 */
export type District = { name: string; parents: readonly string[] };
export const DISTRICTS: Readonly<Record<string, readonly District[]>> = {
  "Andhra Pradesh": [
    {name: "Alluri Sitharama Raju", parents: ["Visakhapatnam", "East Godavari"]},
    {name: "Anakapalli", parents: ["Visakhapatnam"]},
    {name: "Ananthapuramu", parents: ["Anantapur"]},
    {name: "Annamayya", parents: ["YSR Kadapa", "Kadapa", "YSR", "Chittoor"]},
    {name: "Bapatla", parents: ["Guntur", "Prakasam"]},
    {name: "Chittoor", parents: []},
    {name: "Dr. B.R. Ambedkar Konaseema", parents: ["East Godavari", "Konaseema"]},
    {name: "East Godavari", parents: []},
    {name: "Eluru", parents: ["West Godavari", "Krishna"]},
    {name: "Guntur", parents: []},
    {name: "Kakinada", parents: ["East Godavari"]},
    {name: "Krishna", parents: []},
    {name: "Kurnool", parents: []},
    {name: "Markapuram", parents: ["Prakasam"]},
    {name: "Nandyal", parents: ["Kurnool"]},
    {name: "NTR", parents: ["Krishna"]},
    {name: "Palnadu", parents: ["Guntur"]},
    {name: "Parvathipuram Manyam", parents: ["Vizianagaram", "Srikakulam"]},
    {name: "Polavaram", parents: ["Alluri Sitharama Raju", "East Godavari"]},
    {name: "Prakasam", parents: []},
    {name: "Sri Potti Sriramulu Nellore", parents: ["Nellore"]},
    {name: "Sri Sathya Sai", parents: ["Ananthapuramu", "Anantapur"]},
    {name: "Srikakulam", parents: []},
    {name: "Tirupati", parents: ["Chittoor", "Nellore"]},
    {name: "Visakhapatnam", parents: []},
    {name: "Vizianagaram", parents: []},
    {name: "West Godavari", parents: []},
    {name: "YSR Kadapa", parents: ["YSR", "Kadapa", "Cuddapah"]},
  ],
  "Telangana": [
    {name: "Adilabad", parents: []},
    {name: "Bhadradri Kothagudem", parents: ["Khammam"]},
    {name: "Hanumakonda", parents: ["Warangal Urban", "Warangal"]},
    {name: "Hyderabad", parents: []},
    {name: "Jagtial", parents: ["Karimnagar", "Jagitial"]},
    {name: "Jangaon", parents: ["Warangal", "Jangoan"]},
    {name: "Jayashankar Bhupalpally", parents: ["Warangal", "Karimnagar", "Jayashankar Bhupalapally"]},
    {name: "Jogulamba Gadwal", parents: ["Mahabubnagar"]},
    {name: "Kamareddy", parents: ["Nizamabad"]},
    {name: "Karimnagar", parents: []},
    {name: "Khammam", parents: []},
    {name: "Kumuram Bheem Asifabad", parents: ["Adilabad", "Kumuram Bheem"]},
    {name: "Mahabubabad", parents: ["Warangal", "Khammam"]},
    {name: "Mahabubnagar", parents: []},
    {name: "Mancherial", parents: ["Adilabad"]},
    {name: "Medak", parents: []},
    {name: "Medchal-Malkajgiri", parents: ["Ranga Reddy", "Rangareddy", "Medchal Malkajgiri"]},
    {name: "Mulugu", parents: ["Jayashankar Bhupalpally", "Warangal"]},
    {name: "Nagarkurnool", parents: ["Mahabubnagar"]},
    {name: "Nalgonda", parents: []},
    {name: "Narayanpet", parents: ["Mahabubnagar"]},
    {name: "Nirmal", parents: ["Adilabad"]},
    {name: "Nizamabad", parents: []},
    {name: "Peddapalli", parents: ["Karimnagar"]},
    {name: "Rajanna Sircilla", parents: ["Karimnagar"]},
    {name: "Rangareddy", parents: ["Ranga Reddy"]},
    {name: "Sangareddy", parents: ["Medak"]},
    {name: "Siddipet", parents: ["Medak", "Karimnagar", "Warangal"]},
    {name: "Suryapet", parents: ["Nalgonda"]},
    {name: "Vikarabad", parents: ["Ranga Reddy", "Rangareddy", "Mahabubnagar"]},
    {name: "Wanaparthy", parents: ["Mahabubnagar"]},
    {name: "Warangal", parents: ["Warangal Rural"]},
    {name: "Yadadri Bhuvanagiri", parents: ["Nalgonda"]},
  ],
  "Karnataka": [
    {name: "Bagalkote", parents: ["Bagalkot"]},
    {name: "Ballari", parents: ["Bellary"]},
    {name: "Belagavi", parents: ["Belgaum"]},
    {name: "Bengaluru Rural", parents: ["Bangalore Rural", "Bengaluru North"]},
    {name: "Bengaluru South", parents: ["Ramanagara"]},
    {name: "Bengaluru Urban", parents: ["Bangalore Urban", "Bangalore", "Bengaluru"]},
    {name: "Bidar", parents: []},
    {name: "Chamarajanagar", parents: ["Chamrajnagar"]},
    {name: "Chikkaballapura", parents: ["Chikballapur"]},
    {name: "Chikkamagaluru", parents: ["Chikmagalur"]},
    {name: "Chitradurga", parents: []},
    {name: "Dakshina Kannada", parents: []},
    {name: "Davanagere", parents: ["Davangere"]},
    {name: "Dharwad", parents: []},
    {name: "Gadag", parents: []},
    {name: "Hassan", parents: []},
    {name: "Haveri", parents: []},
    {name: "Kalaburagi", parents: ["Gulbarga"]},
    {name: "Kodagu", parents: ["Coorg"]},
    {name: "Kolar", parents: []},
    {name: "Koppal", parents: []},
    {name: "Mandya", parents: []},
    {name: "Mysuru", parents: ["Mysore"]},
    {name: "Raichur", parents: []},
    {name: "Shivamogga", parents: ["Shimoga"]},
    {name: "Tumakuru", parents: ["Tumkur"]},
    {name: "Udupi", parents: []},
    {name: "Uttara Kannada", parents: []},
    {name: "Vijayanagara", parents: ["Ballari", "Bellary"]},
    {name: "Vijayapura", parents: ["Bijapur"]},
    {name: "Yadgir", parents: []},
  ],
};

/** Spellings VoiceLink is known to want for what the PIN directory or a person writes (probe of 25 Nov 2026). */
export const VOICELINK_SPELLING: Readonly<Record<string, string>> = { anantapur: "Ananthapuramu", ananthapur: "Ananthapuramu", anantapuramu: "Ananthapuramu", ananthapuram: "Ananthapuramu", anantapuram: "Ananthapuramu", cuddapah: "YSR Kadapa", kadapa: "YSR Kadapa", ysr: "YSR Kadapa", "y.s.r.": "YSR Kadapa", "y.s.r. kadapa": "YSR Kadapa" };
export const voicelinkCity = (name: string): string => VOICELINK_SPELLING[name.trim().toLowerCase()] ?? name.trim();

const key = (s: string): string => s.trim().toLowerCase();
/**
 * The choices for the city, in order, without repeats: the PIN's district (as VoiceLink spells it), the PIN's other names (block, post offices), then the state's districts and their old names. `first` is the one chosen already
 * (the PIN's district), or null when the PIN gave none.
 */
export function cityChoices(state: string, pin: { district: string | null; names: readonly string[] } | null): { options: string[]; first: string | null } {
  const out: string[] = [];
  const add = (n: string | null | undefined) => {
    const v = n ? voicelinkCity(n) : "";
    if (v.length >= 2 && v.length <= 60 && !out.some((x) => key(x) === key(v))) out.push(v);
  };
  add(pin?.district);
  for (const n of pin?.names ?? []) add(n);
  const list = DISTRICTS[state] ?? [];
  for (const d of list) add(d.name);
  for (const d of list) for (const p of d.parents) add(p);
  return { options: out, first: pin?.district ? voicelinkCity(pin.district) : null };
}
