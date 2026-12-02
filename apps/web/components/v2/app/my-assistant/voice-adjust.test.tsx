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

describe("Adjust beside a voice: the controls (C1's voice-options-preview.md)", () => {
  it("draws ONLY the controls the voice has, and says plainly which numbers it does not have", () => {
    mount(voiceWith(TE));
    expect([...panel().querySelectorAll("[data-control]")].map((c) => c.getAttribute("data-control"))).toEqual(["speed", "volume", "address", "style"]);
    expect(screen.getByText("This voice has no pitch setting.")).toBeInTheDocument();
    expect(screen.getByText("This voice has no 'how lively' setting.")).toBeInTheDocument();
    cleanup();
    mount(voiceWith(SARVAM, { noControls: [] }));
    expect([...panel().querySelectorAll("[data-control]")].map((c) => c.getAttribute("data-control"))).toEqual(["speed", "volume", "pitch", "variation", "style"]);
    expect(document.querySelector('[data-control="address"]')).toBeNull(); // a language with no address word shows none
    expect(document.querySelector('[data-part="vo-none"]')).toBeNull();
  });
  it("a slider has the voice's own range and step; the address list is andi, sir, madam or 'as the call decides'", () => {
    mount(voiceWith(TE));
    const speed = screen.getByLabelText("Speed") as HTMLInputElement;
    expect([speed.min, speed.max, speed.step, speed.value]).toEqual(["0.75", "1.25", "0.05", "1"]);
    expect([...(screen.getByLabelText("What it calls the person") as HTMLSelectElement).options].map((o) => o.textContent)).toEqual(["As the call decides", "andi", "sir", "madam"]);
  });
  it("starts from what the workspace saved for this voice", () => {
    mount(voiceWith(TE, { savedOptions: { speed: 1.1, address: "andi", style: "calm_caring" } }));
    expect((screen.getByLabelText("Speed") as HTMLInputElement).value).toBe("1.1");
    expect((screen.getByLabelText("What it calls the person") as HTMLSelectElement).value).toBe("andi");
    expect((screen.getByLabelText("Speaking style") as HTMLSelectElement).value).toBe("calm_caring");
  });
  it("a voice with no controls draws nothing", () => {
    mount(voiceWith(null));
    expect(panel()).toBeNull();
  });
});

describe("ONE Hear it: a sample of the real call with ALL the options together", () => {
  it("nothing is asked and no player exists before the press; it says to press Hear it", () => {
    const { hear } = mount(voiceWith(TE));
    expect(hear).not.toHaveBeenCalled();
    expect(document.querySelector("audio")).toBeNull();
    expect(screen.getByText("Press Hear it to hear this setting")).toBeInTheDocument();
  });
  it("sends EVERY value in ONE request (not only the last one changed); a control left alone is null = the voice's own", async () => {
    const { hear } = mount(voiceWith(TE));
    fireEvent.change(screen.getByLabelText("Speed"), { target: { value: "1.1" } });
    fireEvent.change(screen.getByLabelText("What it calls the person"), { target: { value: "madam" } });
    fireEvent.change(screen.getByLabelText("Speaking style"), { target: { value: "calm_caring" } });
    await press(hearBtn());
    expect(hear).toHaveBeenCalledTimes(1);
    expect(hear).toHaveBeenCalledWith({ speed: 1.1, volume: null, address: "madam", style: "calm_caring" });
  });
  it("a control the voice does not have is never sent", async () => {
    const { hear } = mount(voiceWith(SARVAM, { noControls: [] }));
    await press(hearBtn());
    const sent = hear.mock.calls[0][0] as Record<string, unknown>;
    expect(Object.keys(sent).sort()).toEqual(["pitch", "speed", "style", "variation", "volume"]);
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
    expect(screen.queryByText("Press Hear it to hear this setting")).toBeNull();
  });
  it("ANY change clears the old sample and says to press Hear it again (what was heard is not what is set)", async () => {
    mount(voiceWith(TE));
    await press(hearBtn());
    expect(document.querySelector("audio")).not.toBeNull();
    fireEvent.change(screen.getByLabelText("Volume"), { target: { value: "1.2" } });
    expect(document.querySelector("audio")).toBeNull();
    expect(screen.getByText("Press Hear it to hear this setting")).toBeInTheDocument();
  });
  it("while the sample is made the button is off (one press = one paid render) and says so", async () => {
    let finish: (v: unknown) => void = () => undefined;
    const hear = vi.fn(() => new Promise((r) => (finish = r)));
    mount(voiceWith(TE), { hear: hear as never });
    fireEvent.click(hearBtn());
    await waitFor(() => expect(screen.getByRole("button", { name: "Making the sample…" })).toBeDisabled());
    fireEvent.click(screen.getByRole("button", { name: "Making the sample…" }));
    expect(hear).toHaveBeenCalledTimes(1);
    await act(async () => finish({ ok: true, preview: sample() }));
    expect(hearBtn()).not.toBeDisabled();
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
  it("a quick preset only FILLS the controls (the person can still change them), and clears the old sample", async () => {
    mount(voiceWith(TE), { presets: [{ id: "calm", name: "Calm", options: { speed: 0.9 } }] });
    await press(hearBtn());
    await press(screen.getByRole("button", { name: "Calm" }));
    expect((screen.getByLabelText("Speed") as HTMLInputElement).value).toBe("0.9");
    expect(document.querySelector("audio")).toBeNull();
    fireEvent.change(screen.getByLabelText("Speed"), { target: { value: "1" } });
    expect((screen.getByLabelText("Speed") as HTMLInputElement).value).toBe("1");
  });
  it("no preset buttons when the list is empty (the owner has not approved any by ear)", () => {
    mount(voiceWith(TE));
    expect(document.querySelector('[data-part="vo-presets"]')).toBeNull();
  });
});

describe("Use this voice: saves exactly what was heard", () => {
  it("is off until the CURRENT settings were heard; then it sends those options with the preview id", async () => {
    const { use } = mount(voiceWith(TE));
    expect(useBtn()).toBeDisabled();
    expect(useBtn()).toHaveTextContent("Press Hear it first, then use this voice");
    fireEvent.change(screen.getByLabelText("Speed"), { target: { value: "1.1" } });
    fireEvent.change(screen.getByLabelText("What it calls the person"), { target: { value: "andi" } });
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
    fireEvent.change(screen.getByLabelText("Speed"), { target: { value: "1.2" } });
    expect(useBtn()).toBeDisabled();
    await press(useBtn());
    expect(use).not.toHaveBeenCalled();
  });
  it("sir and madam can be saved (owner, 2 Dec 2026), with a plain warning that every caller will be called that", async () => {
    const { use } = mount(voiceWith(TE));
    const select = screen.getByLabelText("What it calls the person");
    expect(screen.getByText("andi until it knows the caller; then sir for men, madam for women.")).toBeInTheDocument(); // the help of 'As the call decides'
    fireEvent.change(select, { target: { value: "sir" } });
    expect(screen.getByText("Every caller will be called sir, even if the caller is a woman.")).toBeInTheDocument();
    expect(screen.queryByText("andi until it knows the caller; then sir for men, madam for women.")).toBeNull();
    fireEvent.change(select, { target: { value: "madam" } });
    expect(screen.getByText("Every caller will be called madam, even if the caller is a man.")).toBeInTheDocument();
    expect(screen.queryByText(/listen/i)).toBeNull(); // no "listen only" anywhere
    await press(hearBtn());
    expect(useBtn()).not.toBeDisabled();
    expect(useBtn()).toHaveTextContent("Use this voice with these settings");
    await press(useBtn());
    expect(use).toHaveBeenCalledWith({ speed: null, volume: null, address: "madam", style: null }, "9f1c0e2a7b44d3a1");
  });
  it("the sir/madam warning disappears when the choice goes back to andi or 'as the call decides'", () => {
    mount(voiceWith(TE));
    const select = screen.getByLabelText("What it calls the person");
    fireEvent.change(select, { target: { value: "sir" } });
    expect(document.querySelector('[data-part="vo-addr-warn"]')).not.toBeNull();
    fireEvent.change(select, { target: { value: "andi" } });
    expect(document.querySelector('[data-part="vo-addr-warn"]')).toBeNull();
    fireEvent.change(select, { target: { value: "auto" } });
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
  it("the panel opens under the list (one at a time), Hear it asks for THIS voice in THIS language, and Use this voice picks it", async () => {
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
  it("a tuned voice with the owner's own name is its own row with the badge and an Adjust button, and the plain voice stays listed under its own name", () => {
    const tuned = { ...MOCK_VOICES.find((v) => v.id === "te-ramya")!, id: "te-ramya_vani", name: "Test tuned voice", tuned: true, baseVoiceId: "te-ramya", tunedNote: "Delivery: pace 1.1.", provider: "cartesia" as const, controls: parseControls(TE) };
    base([tuned, ...withControls]);
    const row = document.querySelector('[data-voice="te-ramya_vani"]') as HTMLElement;
    expect(within(row).getByText("Test tuned voice")).toBeInTheDocument();
    expect(row).toHaveTextContent("Tuned by");
    expect(row).toHaveTextContent("Voice by Cartesia");
    expect(row).toHaveTextContent("Delivery: pace 1.1.");
    expect(document.querySelector('[data-voice="te-ramya"]')).not.toBeNull();
    expect(row.querySelector("[data-adjust]")).not.toBeNull();
  });
});
