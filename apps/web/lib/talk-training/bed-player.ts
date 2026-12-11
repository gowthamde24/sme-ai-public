import type { PhoneBand } from "@/lib/voice-picker/options";

/**
 * "Hear it" for the background sound's level: ONE loop, played through a Web Audio gain node so that the level is the level a call uses (`gain = 10^(dB/20)`; `audio.volume` is not used: iOS ignores it, and a sound at the wrong level would
 * mislead). The context is made inside the tap that asked (browsers start audio only then). Nothing is fetched before it. No Web Audio, or a file that cannot be read = false, and nothing plays.
 */
export type BedPlayer = { setLevel: (db: number) => void; stop: () => void };
export const gainOfDb = (db: number): number => 10 ** (db / 20);

type Ctx = Pick<AudioContext, "createGain" | "createBufferSource" | "decodeAudioData" | "resume" | "close" | "destination"> & Partial<Pick<AudioContext, "createBiquadFilter" | "createDynamicsCompressor">>;

/** The loop goes through the phone line's band (the numbers the API sends), so voice and background sound like one call. For high-pass and low-pass, Web Audio reads Q in decibels. */
function connectThroughPhone(context: Ctx, from: AudioNode, band: PhoneBand): void {
  if (!context.createBiquadFilter || !context.createDynamicsCompressor) return void from.connect(context.destination);
  const filter = (type: "highpass" | "lowpass", hz: number) => {
    const node = context.createBiquadFilter!();
    node.type = type;
    node.frequency.value = hz;
    node.Q.value = 20 * Math.log10(band.q);
    return node;
  };
  const makeup = context.createGain();
  makeup.gain.value = band.makeupGain;
  const limit = context.createDynamicsCompressor();
  limit.threshold.value = -1;
  limit.ratio.value = 20;
  limit.attack.value = 0.003;
  const high = filter("highpass", band.highpassHz);
  const low = filter("lowpass", band.lowpassHz);
  from.connect(high);
  high.connect(low);
  low.connect(makeup);
  makeup.connect(limit);
  limit.connect(context.destination);
}
export const browserContext = (): Ctx | null => {
  if (typeof window === "undefined") return null;
  const Make = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  try {
    return Make ? new Make() : null;
  } catch {
    return null;
  }
};

/** Starts the loop at `db`. `context` must be made by the caller in the tap itself. */
export async function playBed(context: Ctx, url: string, db: number, read: typeof fetch = fetch, band: PhoneBand | null = null): Promise<BedPlayer | null> {
  try {
    void context.resume();
    const answer = await read(url);
    if (!answer.ok) throw new Error("bed");
    const buffer = await context.decodeAudioData(await answer.arrayBuffer());
    const gain = context.createGain();
    gain.gain.value = gainOfDb(db);
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.loop = true;
    source.connect(gain);
    if (band) connectThroughPhone(context, gain, band);
    else gain.connect(context.destination);
    source.start();
    return {
      setLevel: (next) => {
        gain.gain.value = gainOfDb(next);
      },
      stop: () => {
        try {
          source.stop();
        } catch {
          /* already stopped */
        }
        void context.close();
      },
    };
  } catch {
    void context.close();
    return null;
  }
}
