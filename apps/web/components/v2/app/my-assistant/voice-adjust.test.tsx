import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

import { wordsFor } from "@/i18n/app-words";
import { CALL_LANG_NAMES } from "@/lib/assistant/types";
import { parseControls, type OptionsPreview, type OptionVoice } from "@/lib/voice-picker/options";
import { MOCK_VOICES } from "@/lib/voice-picker/types";

import { VoiceCard } from "./VoiceCard";
import VoiceAdjust from "./VoiceAdjust";

const W = wordsFor("en", ["vc.", "vo."], ["otp.style.professional", "otp.style.calm_caring", "otp.style.cheerful", "otp.style.confident"]);
const WAV = btoa("RIFF....WAVEfmt ");
const RANGES = { speed: { min: 0.75, max: 1.25, step: 0.05, default: 1 }, volume: { min: 0.5, max: 1.5, step: 0.1, default: 1 } };
const STYLES = ["auto", "friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident"];
const TE = { ...RANGES, address: ["auto", "andi", "sir", "madam"], style: STYLES }; // Telugu on Cartesia: speed, volume, address, style (no pitch, no variation)
const SARVAM = { ...RANGES, pitch: { min: -0.3, max: 0.3, step: 0.05, default: 0 }, variation: { min: 0.3, max: 0.9, step: 0.05, default: 0.5 }, style: STYLES }; // Hindi on Sarvam: no address
const voiceWith = (raw: unknown, over: Partial<OptionVoice> = {}): OptionVoice => ({ ...MOCK_VOICES.find((v) => v.id === "te-ramya")!, controls: parseControls(raw), noControls: raw === TE ? ["pitch", "variation"] : [], ...over });
const sample = (over: Partial<OptionsPreview> = {}): OptionsPreview => ({ previewId: "9f1c0e2a7b44d3a1", cached: false, voiceId: "te-ramya", script: [{ who: "assistant", text: "Namaste, this is Ravi's assistant.", spoken: true }, { who: "caller", text: "Yes, tell me.", spoken: false }, { who: "assistant", text: "Would Saturday suit you?", spoken: true }], applied: {}, notApplied: [], mime: "audio/wav", base64: WAV, seconds: 19.4, ...over });

const created: string[] = [];
beforeEach(() => {
  created.length = 0;
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => { created.push("blob"); return "blob:sample"; }, revokeObjectURL: () => undefined }));
  Object.defineProperty(HTMLMediaElement.prototype, "play", { configurable: true, value: vi.fn(async () => undefined) });
});
afterEach(() => {
  cleanup();
  refresh.mockReset();
  vi.unstubAllGlobals();
});

function mount(voice: OptionVoice, over: { hear?: ReturnType<typeof vi.fn>; use?: ReturnType<typeof vi.fn>; presets?: { id: string; name: string; options: Record<string, number> }[] } = {}) {
  const hear = over.hear ?? vi.fn(async (_o: Record<string, unknown>) => ({ ok: true as const, preview: sample() }));
  const use = over.use ?? vi.fn(async (_o: Record<string, unknown>, _h: string) => ({ ok: true as const }));
  const onClose = vi.fn();
  render(<VoiceAdjust words={W} voice={voice} presets={over.presets ?? []} hear={hear as never} use={use as never} onClose={onClose} />);
  return { hear, use, onClose };
}
const panel = () => document.querySelector('[data-part="vo-adjust"]') as HTMLElement;
const press = async (el: HTMLElement) => act(async () => void fireEvent.click(el));
const hearBtn = () => screen.getByRole("button", { name: /^Hear it$|^Making the sample/ });
const useBtn = () => document.querySelector('[data-part="vo-use"]') as HTMLButtonElement;

const group = (name: string) => screen.getByRole("radiogroup", { name: name === "Style presets" ? "Voice style" : name === "Speaking style" ? "Tone" : name });
// the words of a button (a Tone button also has a one-line example under its name)
const lab = (r: HTMLElement) => (r.querySelector('[data-part="vo-tone-name"]')?.textContent ?? r.textContent ?? "").replace("✓ ", "").trim();
const radio = (g: string, name: string) => within(group(g)).getAllByRole("radio").find((r) => lab(r) === name) as HTMLElement;
const labels = (g: string) => within(group(g)).getAllByRole("radio").map(lab);
const pick = (g: string, name: string) => fireEvent.click(radio(g, name));
const checked = (g: string) => within(group(g)).getAllByRole("radio").filter((r) => r.getAttribute("aria-checked") === "true").map(lab);

describe("Adjust beside a voice: buttons, not sliders (owner, 2 Dec 2026)", () => {
  it("first level: ONLY Speed and the address (and Voice style when there are presets); everything else is behind ONE 'More options'; a row the voice does not have is not drawn and not explained", () => {
    mount(voiceWith(TE));
    const rows = () => [...panel().querySelectorAll("[data-row]")].map((c) => c.getAttribute("data-row"));
    expect(rows()).toEqual(["speed", "address", "volume", "style", "speed-outer"]);
    const more = document.querySelector('[data-part="vo-more"]') as HTMLDetailsElement;
    expect(more.open).toBe(false);
    expect(more).toContainElement(group("Volume"));
    expect(more).toContainElement(group("Tone"));
    expect(more).not.toContainElement(group("Speed"));
    expect(more).not.toContainElement(group("What it calls the person"));
    expect(document.querySelectorAll('input[type="range"]')).toHaveLength(0); // no sliders
    expect(screen.queryByText("This voice has no pitch setting.")).toBeNull(); // not explained: simply not drawn
    expect(screen.queryByText("This voice has no 'how lively' setting.")).toBeNull();
    cleanup();
    mount(voiceWith(SARVAM, { noControls: [] }));
    expect([...panel().querySelectorAll("[data-row]")].map((c) => c.getAttribute("data-row"))).toEqual(["speed", "volume", "style", "speed-outer", "pitch", "variation"]);
    expect(document.querySelector('[data-row="address"]')).toBeNull(); // a language with no address word shows none
    expect(document.querySelector('[data-part="vo-none"]')).toBeNull();
  });
  it("no plain-language trap on the first level: no 'pitch', 'variation', 'temperature' or 'preset' outside More options", () => {
    mount(voiceWith(SARVAM, { noControls: [] }), { presets: [{ id: "calm", name: "Calm", options: { speed: 0.9 } }] as never });
    const more = document.querySelector('[data-part="vo-more"]') as HTMLElement;
    const first = panel().cloneNode(true) as HTMLElement;
    first.querySelector('[data-part="vo-more"]')?.remove();
    expect(first.textContent).not.toMatch(/pitch|variation|temperature|preset/i);
    expect(more.textContent).toMatch(/Pitch/);
  });
  it("only ONE row says what a voice lacks: 'This voice has no volume setting.', inside More options", () => {
    mount(voiceWith({ speed: RANGES.speed, style: STYLES }, { noControls: ["volume", "pitch", "variation"] }));
    const more = document.querySelector('[data-part="vo-more"]') as HTMLElement;
    expect(more).toHaveTextContent("This voice has no volume setting.");
    expect(screen.queryByText("This voice has no pitch setting.")).toBeNull();
    expect(screen.queryByText("This voice has no 'how lively' setting.")).toBeNull();
  });
  it("Speed has THREE buttons (Slower, Normal, Faster); the two outer steps (Very slow, Very fast) wait under More; Volume three, the address four, Tone eight with a line each", () => {
    mount(voiceWith(SARVAM, { noControls: [] }));
    expect(labels("Speed")).toEqual(["Slower", "Normal", "Faster"]);
    expect(labels("Even slower or faster")).toEqual(["Very slow", "Very fast"]);
    expect(labels("Volume")).toEqual(["Softer", "Normal", "Louder"]);
    expect(labels("Pitch")).toEqual(["Lower", "Normal", "Higher"]);
    expect(labels("How lively")).toEqual(["Calmer", "Normal", "Livelier"]);
    const more = document.querySelector('[data-part="vo-more"]') as HTMLDetailsElement;
    expect(more).toContainElement(group("Pitch"));
    expect(more).toContainElement(group("Even slower or faster"));
    cleanup();
    mount(voiceWith(TE));
    expect(labels("What it calls the person")).toEqual(["As the call decides", "andi", "sir", "madam"]);
    expect(labels("Speaking style")).toEqual(["As set for your assistant", "Friendly", "Respectful", "Short and quick", "Professional", "Calm and caring", "Cheerful", "Confident"]);
    expect(within(group("Speaking style")).getAllByRole("radio")).toHaveLength(8);
    expect(group("Speaking style")).toHaveTextContent("Slow and gentle: reassuring for a worried caller.");
  });
  it("a step the voice's range does not take is not drawn (a voice that tops out at 1.05 has no Fast)", () => {
    mount(voiceWith({ speed: { min: 0.8, max: 1.05, step: 0.05, default: 1 } }));
    expect(labels("Speed")).toEqual(["Slower", "Normal"]);
    expect(labels("Even slower or faster")).toEqual(["Very slow"]);
  });
  it("the chosen button has the soft brand tint and a tick, not colour alone; every button is a 44 px target; Normal is chosen to begin with", () => {
    mount(voiceWith(TE));
    expect(checked("Speed")).toEqual(["Normal"]);
    expect(radio("Speed", "Normal").textContent).toContain("✓");
    expect(radio("Speed", "Normal").className).toContain("bg-brand-bg");
    expect(radio("Speed", "Faster").textContent).not.toContain("✓");
    for (const r of document.querySelectorAll('[role="radio"]')) expect(r.className).toContain("min-h-[44px]");
    pick("Speed", "Faster");
    expect(checked("Speed")).toEqual(["Faster"]);
    expect(radio("Speed", "Faster").textContent).toContain("✓");
    expect(radio("Speed", "Normal").textContent).not.toContain("✓");
  });
  it("starts from what the workspace saved for this voice (an old in-between number shows as the nearest button)", () => {
    mount(voiceWith(TE, { savedOptions: { speed: 1.1, volume: 0.8, address: "andi", style: "calm_caring" } }));
    expect(checked("Speed")).toEqual(["Faster"]);
    expect(checked("Volume")).toEqual(["Softer"]);
    expect(checked("What it calls the person")).toEqual(["andi"]);
    expect(checked("Speaking style")).toEqual(["Calm and caring"]);
    cleanup();
    mount(voiceWith(TE, { savedOptions: { speed: 1.2 } }));
    expect(checked("Speed")).toEqual([]); // Very fast is one of the outer steps, under More
    expect(checked("Even slower or faster")).toEqual(["Very fast"]);
  });
  it("a voice with no controls draws nothing", () => {
    mount(voiceWith(null));
    expect(panel()).toBeNull();
  });
});

describe("Voice style (C1's option_presets; empty until the owner approves each by ear)", () => {
  const PRESETS = [{ id: "calm", name: "Calm", options: { speed: 0.9, volume: 0.8 } }, { id: "warm", name: "Warm", options: { speed: 1, style: "friendly" } }, { id: "quick", name: "Quick", options: { speed: 1.1 } }] as never;
  it("a row of three plain buttons (Calm, Warm, Quick) titled 'Voice style', right under the heading; no badge, no 'preset'", () => {
    mount(voiceWith(TE), { presets: PRESETS });
    const row = document.querySelector('[data-part="vo-presets"]') as HTMLElement;
    expect(within(row).getAllByRole("radio").map(lab)).toEqual(["Calm", "Warm", "Quick"]);
    expect(row).toHaveTextContent("Voice style");
    expect(row.textContent).not.toMatch(/preset|Tuned by/i);
    expect(panel().firstElementChild?.nextElementSibling).toBe(row); // right under the heading
  });
  it("a preset only FILLS the buttons below (they show it), the person can still change them, and it clears the old sample", async () => {
    mount(voiceWith(TE), { presets: PRESETS });
    await press(hearBtn());
    expect(document.querySelector("audio")).not.toBeNull();
    fireEvent.click(radio("Style presets", "Calm"));
    expect(checked("Speed")).toEqual(["Slower"]);
    expect(checked("Volume")).toEqual(["Softer"]);
    expect(checked("Style presets")).toEqual(["Calm"]);
    expect(document.querySelector("audio")).toBeNull();
    pick("Volume", "Louder"); // changed by hand: the preset is no longer the chosen one
    expect(checked("Style presets")).toEqual([]);
    fireEvent.click(radio("Style presets", "Warm")); // a preset may carry the style too
    expect(checked("Speaking style")).toEqual(["Friendly"]);
  });
  it("no preset row when the list is empty", () => {
    mount(voiceWith(TE));
    expect(document.querySelector('[data-part="vo-presets"]')).toBeNull();
  });
});

describe("C1's shapes: presets per provider, steps from the API", () => {
  const BY = [{ id: "calm", name: "Calm", byProvider: { cartesia: { speed: 0.9, volume: 0.8, style: "calm_caring" }, sarvam: { speed: 0.9, volume: 0.8, pitch: -0.15, variation: 0.4, style: "calm_caring" } } }, { id: "quick", name: "Quick", byProvider: { cartesia: { speed: 1.2, style: "quick" } } }] as never;
  it("a preset fills the numbers for THIS voice's provider, Normal for every number it does not name, and its style chip", () => {
    mount(voiceWith(TE, { provider: "cartesia", savedOptions: { speed: 1.1, volume: 1.2, address: "andi" } }), { presets: BY });
    fireEvent.click(radio("Style presets", "Calm"));
    expect(checked("Speed")).toEqual(["Slower"]);
    expect(checked("Volume")).toEqual(["Softer"]);
    expect(checked("Speaking style")).toEqual(["Calm and caring"]);
    expect(checked("What it calls the person")).toEqual(["andi"]); // a preset never touches the address
    fireEvent.click(radio("Style presets", "Quick"));
    expect(checked("Speed")).toEqual([]); // 1.2 is Very fast, an outer step under More
    expect(checked("Even slower or faster")).toEqual(["Very fast"]);
    expect(checked("Volume")).toEqual(["Normal"]); // not named by Quick: Normal
    expect(checked("Speaking style")).toEqual(["Short and quick"]);
  });
  it("a Sarvam voice takes the Sarvam numbers (pitch and how lively too); a preset with none for its provider is not drawn", () => {
    mount(voiceWith(SARVAM, { provider: "sarvam", noControls: [] }), { presets: BY });
    expect(labels("Style presets")).toEqual(["Calm"]); // Quick has no Sarvam numbers here
    fireEvent.click(radio("Style presets", "Calm"));
    expect(checked("Pitch")).toEqual(["Lower"]);
    expect(checked("How lively")).toEqual(["Calmer"]);
  });
  it("with no provider known for the voice, a per-provider preset is not drawn (nothing is guessed)", () => {
    mount(voiceWith(TE), { presets: BY });
    expect(document.querySelector('[data-part="vo-presets"]')).toBeNull();
  });
  it("the buttons come from the API's `steps` (C1's ids, values and the voice's own range), with the owner's words for the ids it knows", async () => {
    const steps = [{ id: "slow", label: "Slow", value: 0.85 }, { id: "slower", label: "Slower", value: 0.9 }, { id: "normal", label: "Normal", value: null }, { id: "faster", label: "Faster", value: 1.1 }, { id: "fast", label: "Fast", value: 1.2 }];
    const { hear } = mount(voiceWith({ ...TE, speed: { ...RANGES.speed, steps } }));
    expect(labels("Speed")).toEqual(["Slower", "Normal", "Faster"]);
    expect(labels("Even slower or faster")).toEqual(["Very slow", "Very fast"]);
    pick("Even slower or faster", "Very fast");
    await press(hearBtn());
    expect((hear.mock.calls[0][0] as Record<string, unknown>).speed).toBe(1.2);
  });
  it("the three speed buttons follow the steps just below and above Normal whatever their ids are (a step the web has no word for is still Faster)", () => {
    mount(voiceWith({ ...TE, speed: { ...RANGES.speed, steps: [{ id: "normal", label: "Normal", value: null }, { id: "turbo", label: "Turbo", value: 1.2 }] } }));
    expect(labels("Speed")).toEqual(["Normal", "Faster"]);
  });
});

describe("ONE Hear it: a sample of the real call with ALL the options together", () => {
  it("nothing is asked and no player exists before the press; one plain line under Hear it says what will happen", () => {
    const { hear } = mount(voiceWith(TE));
    expect(hear).not.toHaveBeenCalled();
    expect(document.querySelector("audio")).toBeNull();
    expect(document.querySelector('[data-part="vo-hear-note"]')).toHaveTextContent("You will hear a short sample of a call with these settings.");
  });
  it("sends EVERY value in ONE request with the FIXED numbers of the buttons (Normal = null, the voice's own)", async () => {
    const { hear } = mount(voiceWith(TE));
    pick("Speed", "Faster");
    pick("What it calls the person", "madam");
    pick("Speaking style", "Calm and caring");
    await press(hearBtn());
    expect(hear).toHaveBeenCalledTimes(1);
    expect(hear).toHaveBeenCalledWith({ speed: 1.1, volume: null, address: "madam", style: "calm_caring" });
    pick("Even slower or faster", "Very slow");
    pick("Volume", "Louder");
    await press(hearBtn());
    expect(hear).toHaveBeenLastCalledWith({ speed: 0.85, volume: 1.2, address: "madam", style: "calm_caring" });
    pick("Speed", "Normal");
    await press(hearBtn());
    expect((hear.mock.calls[2][0] as Record<string, unknown>).speed).toBeNull();
  });
  it("a control the voice does not have is never sent; More options (pitch, how lively) are sent with their steps", async () => {
    const { hear } = mount(voiceWith(SARVAM, { noControls: [] }));
    pick("Pitch", "Higher");
    pick("How lively", "Livelier");
    await press(hearBtn());
    const sent = hear.mock.calls[0][0] as Record<string, unknown>;
    expect(Object.keys(sent).sort()).toEqual(["pitch", "speed", "style", "variation", "volume"]);
    expect(sent).toMatchObject({ pitch: 0.15, variation: 0.7, speed: null });
    expect("address" in sent).toBe(false);
  });
  it("then ONE player with the sample (a blob), the sample lines with the caller's marked as text only, and a plain note that it is a sample, not a real customer", async () => {
    mount(voiceWith(TE));
    await press(hearBtn());
    const audio = document.querySelector("audio") as HTMLAudioElement;
    expect(audio).not.toBeNull();
    expect(audio.getAttribute("src")).toBe("blob:sample");
    expect(created).toHaveLength(1);
    expect(screen.getByText(/sounds on a call with these settings\. The lines are sample lines, not a real customer\./)).toBeInTheDocument();
    const lines = [...document.querySelectorAll('[data-part="vo-script"] li')].map((li) => li.textContent);
    expect(lines).toEqual(["Assistant: Namaste, this is Ravi's assistant.", "Customer (text only): Yes, tell me.", "Assistant: Would Saturday suit you?"]);
  });
  it("ANY change clears the old sample and says to press Hear it again (what was heard is not what is set)", async () => {
    mount(voiceWith(TE));
    await press(hearBtn());
    expect(document.querySelector("audio")).not.toBeNull();
    pick("Volume", "Louder");
    expect(document.querySelector("audio")).toBeNull();
    expect(document.querySelector('[data-part="vo-hear-note"]')).not.toBeNull(); // the plain line stays; the old sample is gone
  });
  it("while the sample is made the button is off (one press = one paid render) and so are the choices", async () => {
    let finish: (v: unknown) => void = () => undefined;
    const hear = vi.fn(() => new Promise((r) => (finish = r)));
    mount(voiceWith(TE), { hear: hear as never });
    fireEvent.click(hearBtn());
    await waitFor(() => expect(screen.getByRole("button", { name: "Making the sample…" })).toBeDisabled());
    expect(radio("Speed", "Faster")).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Making the sample…" }));
    expect(hear).toHaveBeenCalledTimes(1);
    await act(async () => finish({ ok: true, preview: sample() }));
    expect(hearBtn()).not.toBeDisabled();
    expect(radio("Speed", "Faster")).not.toBeDisabled();
  });
  it("a control the engine could not do is said, never hidden", async () => {
    mount(voiceWith(TE), { hear: vi.fn(async () => ({ ok: true as const, preview: sample({ notApplied: ["volume"] }) })) });
    await press(hearBtn());
    expect(screen.getByText("These had no effect on this voice: volume.")).toBeInTheDocument();
  });
  it("each refusal is a plain sentence of its own; nothing is played", async () => {
    for (const [error, text] of [["rate", "Too many previews just now. Please wait a minute and try again."], ["unavailable", "Voice preview is not available right now."], ["invalid", "These settings are not accepted for this voice."], ["down", "Could not make the sample. Please try again."]] as const) {
      cleanup();
      mount(voiceWith(TE), { hear: vi.fn(async () => ({ ok: false as const, error })) as never });
      await press(hearBtn());
      expect(screen.getByRole("alert")).toHaveTextContent(text);
      expect(document.querySelector("audio")).toBeNull();
    }
  });
});

describe("Use this voice: saves exactly what was heard", () => {
  it("is off until the CURRENT settings were heard; then it sends those options with the preview id", async () => {
    const { use } = mount(voiceWith(TE));
    expect(useBtn()).toBeDisabled();
    expect(useBtn()).toHaveTextContent("Press Hear it first, then use this voice");
    pick("Speed", "Faster");
    pick("What it calls the person", "andi");
    await press(hearBtn());
    expect(useBtn()).not.toBeDisabled();
    expect(useBtn()).toHaveTextContent("Use this voice with these settings");
    await press(useBtn());
    expect(use).toHaveBeenCalledWith({ speed: 1.1, volume: null, address: "andi", style: null }, "9f1c0e2a7b44d3a1");
    expect(document.querySelector('[data-part="vo-saved"]')).toHaveTextContent("Saved. Calls will use Ramya with these settings.");
  });
  it("a change after the last Hear it turns it off again: a setting nobody heard is never saved", async () => {
    const { use } = mount(voiceWith(TE));
    await press(hearBtn());
    pick("Even slower or faster", "Very fast");
    expect(useBtn()).toBeDisabled();
    await press(useBtn());
    expect(use).not.toHaveBeenCalled();
  });
  it("sir and madam can be saved (owner, 2 Dec 2026), with a plain warning that every caller will be called that", async () => {
    const { use } = mount(voiceWith(TE));
    expect(screen.getByText("andi until it knows the caller; then sir for men, madam for women.")).toBeInTheDocument(); // the help of 'As the call decides'
    pick("What it calls the person", "sir");
    expect(screen.getByText("Every caller will be called sir, even if the caller is a woman.")).toBeInTheDocument();
    expect(screen.queryByText("andi until it knows the caller; then sir for men, madam for women.")).toBeNull();
    pick("What it calls the person", "madam");
    expect(screen.getByText("Every caller will be called madam, even if the caller is a man.")).toBeInTheDocument();
    expect(screen.queryByText(/listen/i)).toBeNull(); // no "listen only" anywhere
    await press(hearBtn());
    expect(useBtn()).not.toBeDisabled();
    await press(useBtn());
    expect(use).toHaveBeenCalledWith({ speed: null, volume: null, address: "madam", style: null }, "9f1c0e2a7b44d3a1");
  });
  it("the sir/madam warning disappears when the choice goes back to andi or 'as the call decides'", () => {
    mount(voiceWith(TE));
    pick("What it calls the person", "sir");
    expect(document.querySelector('[data-part="vo-addr-warn"]')).not.toBeNull();
    pick("What it calls the person", "andi");
    expect(document.querySelector('[data-part="vo-addr-warn"]')).toBeNull();
    pick("What it calls the person", "As the call decides");
    expect(document.querySelector('[data-part="vo-addr-warn"]')).toBeNull();
  });
  it("the API's refusal is said plainly and nothing is shown as saved", async () => {
    mount(voiceWith(TE), { use: vi.fn(async () => ({ ok: false as const, error: "not_heard" })) as never });
    await press(hearBtn());
    await press(useBtn());
    expect(screen.getByRole("alert")).toHaveTextContent("Press Hear it, then use this voice.");
    expect(document.querySelector('[data-part="vo-saved"]')).toBeNull();
  });
});

describe("the voice card: the Adjust button", () => {
  const picker = (voices: OptionVoice[]) => ({ voices, choices: {}, active: {}, gender: "female" as const, fake: false });
  const base = (voices: OptionVoice[], over: Record<string, unknown> = {}) => {
    const adjust = { hear: vi.fn(async () => ({ ok: true as const, preview: sample() })), use: vi.fn(async () => ({ ok: true as const })) };
    render(
      <VoiceCard
        words={W}
        uiLang="en"
        picker={picker(voices)}
        languages={["te"]}
        first="te"
        langNames={CALL_LANG_NAMES}
        endpoint="/x"
        choose={vi.fn(async () => ({ ok: true as const }))}
        hear={null}
        adjust={adjust}
        speaks={null}
        examples={{}}
        draftLangs={[]}
        toneExample={null}
        canEdit
        securityHref="/s"
        testCallHref={null}
        {...over}
      />,
    );
    return adjust;
  };
  const withControls = MOCK_VOICES.map((v) => (v.id === "te-ramya" ? { ...v, controls: parseControls(TE), noControls: ["pitch", "variation"] as ("pitch" | "variation")[] } : v));
  it("only a voice the API sent controls for has an Adjust button; the others have none", () => {
    base(withControls);
    expect(document.querySelectorAll("[data-adjust]")).toHaveLength(1);
    expect(document.querySelector('[data-adjust="te-ramya"]')).not.toBeNull();
  });
  it("no button when the part is off, or the person may not edit", () => {
    cleanup();
    base(withControls, { adjust: null });
    expect(document.querySelector("[data-adjust]")).toBeNull();
    cleanup();
    base(withControls, { canEdit: false });
    expect(document.querySelector("[data-adjust]")).toBeNull();
  });
  it("Hear it asks for THIS voice in THIS language, and Use this voice picks it", async () => {
    const adjust = base(withControls);
    expect(document.querySelector('[data-part="vo-adjust"]')).toBeNull();
    await press(document.querySelector('[data-adjust="te-ramya"]') as HTMLElement);
    expect(document.querySelector('[data-part="vo-adjust"]')).not.toBeNull();
    await waitFor(() => expect(hearBtn()).toBeInTheDocument());
    await press(hearBtn());
    expect(adjust.hear).toHaveBeenCalledWith("te", "te-ramya", { speed: null, volume: null, address: null, style: null });
    await press(useBtn());
    expect(adjust.use).toHaveBeenCalledWith("te", "te-ramya", { speed: null, volume: null, address: null, style: null }, "9f1c0e2a7b44d3a1");
    expect(refresh).toHaveBeenCalled();
    await press(screen.getByRole("button", { name: "Close" }));
    expect(document.querySelector('[data-part="vo-adjust"]')).toBeNull();
  });
  describe("the panel opens INLINE under the voice it was pressed for (owner, 2 Dec 2026)", () => {
    const two = MOCK_VOICES.map((v) => (v.id === "te-ramya" || v.id === "te-karthik" ? { ...v, controls: parseControls(TE), noControls: [] as ("pitch" | "variation")[] } : v));
    const btn = (id: string) => document.querySelector(`[data-adjust="${id}"]`) as HTMLElement;
    const slot = () => document.querySelectorAll('[data-part="vo-adjust"]');
    it("inside the voice's own card (cards layout): the button says Close while it is open and Adjust again after; the rows below move down because the panel is in the flow", async () => {
      base(two);
      expect(btn("te-ramya")).toHaveTextContent("Adjust");
      await press(btn("te-ramya"));
      await waitFor(() => expect(slot()).toHaveLength(1));
      expect(document.querySelector('[data-voice="te-ramya"]')).toContainElement(slot()[0] as HTMLElement);
      expect(btn("te-ramya")).toHaveTextContent("Close");
      expect(btn("te-ramya")).toHaveAttribute("aria-expanded", "true");
      await press(btn("te-ramya"));
      expect(slot()).toHaveLength(0);
      expect(btn("te-ramya")).toHaveTextContent("Adjust");
    });
    it("in the open layout: the panel is the very next thing after the voice's row", async () => {
      base(two, { open: true });
      await press(btn("te-karthik"));
      await waitFor(() => expect(slot()).toHaveLength(1));
      const row = document.querySelector('[data-voice="te-karthik"]') as HTMLElement;
      expect(row.nextElementSibling?.getAttribute("data-part")).toBe("vc-adjust-slot");
      expect(row.nextElementSibling).toContainElement(slot()[0] as HTMLElement);
    });
    it("one at a time: opening another voice's panel closes the first", async () => {
      base(two);
      await press(btn("te-ramya"));
      await waitFor(() => expect(slot()).toHaveLength(1));
      await press(btn("te-karthik"));
      await waitFor(() => expect(document.querySelector('[data-voice="te-karthik"]')).toContainElement(slot()[0] as HTMLElement));
      expect(slot()).toHaveLength(1);
      expect(btn("te-ramya")).toHaveTextContent("Adjust");
    });
    it("focus moves into the panel when it opens and back to that voice's Adjust button when it closes", async () => {
      base(two);
      await press(btn("te-ramya"));
      await waitFor(() => expect(document.activeElement).toBe(slot()[0]));
      await press(within(slot()[0] as HTMLElement).getByRole("button", { name: "Close" }));
      expect(slot()).toHaveLength(0);
      expect(document.activeElement).toBe(btn("te-ramya"));
    });
    it("a voice that sits inside 'See all voices' opens that list by itself", async () => {
      const hidden = { ...MOCK_VOICES.find((v) => v.id === "te-ramya")!, id: "te-extra", name: "Extra", recommended: false, isDefault: false, controls: parseControls(TE), noControls: [] as ("pitch" | "variation")[] };
      base([hidden, ...MOCK_VOICES], { open: true });
      const all = document.querySelector('[data-part="vc-see-all"]') as HTMLDetailsElement;
      expect(all.open).toBe(false);
      expect(all).toContainElement(btn("te-extra"));
      await press(btn("te-extra"));
      await waitFor(() => expect(slot()).toHaveLength(1));
      expect(all.open).toBe(true);
      expect(all).toContainElement(slot()[0] as HTMLElement);
    });
  });
  it("a tuned voice with the owner's own name is its own row with the badge and an Adjust button, and the plain voice stays listed under its own name", () => {
    const tuned = { ...MOCK_VOICES.find((v) => v.id === "te-ramya")!, id: "te-ramya_vani", name: "Test tuned voice", tuned: true, baseVoiceId: "te-ramya", tunedNote: "Delivery: pace 1.1.", provider: "cartesia" as const, controls: parseControls(TE) };
    base([tuned, ...withControls]);
    const row = document.querySelector('[data-voice="te-ramya_vani"]') as HTMLElement;
    expect(within(row).getByText("Test tuned voice")).toBeInTheDocument();
    expect(row).toHaveTextContent("Tuned by");
    expect(row).toHaveTextContent("Voice by a partner company");
    expect(row).not.toHaveTextContent(/Cartesia|Sarvam/);
    expect(row).toHaveTextContent("Delivery: pace 1.1.");
    expect(document.querySelector('[data-voice="te-ramya"]')).not.toBeNull();
    expect(row.querySelector("[data-adjust]")).not.toBeNull();
  });
});
