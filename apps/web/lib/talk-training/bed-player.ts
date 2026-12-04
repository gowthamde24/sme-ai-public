/**
 * "Hear it" for the background sound's level: ONE loop, played through a Web Audio gain node so that the level is the level a call uses (`gain = 10^(dB/20)`; `audio.volume` is not used: iOS ignores it, and a sound at the wrong level would
 * mislead). The context is made inside the tap that asked (browsers start audio only then). Nothing is fetched before it. No Web Audio, or a file that cannot be read = false, and nothing plays.
 */
export type BedPlayer = { setLevel: (db: number) => void; stop: () => void };
export const gainOfDb = (db: number): number => 10 ** (db / 20);

type Ctx = Pick<AudioContext, "createGain" | "createBufferSource" | "decodeAudioData" | "resume" | "close" | "destination">;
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
export async function playBed(context: Ctx, url: string, db: number, read: typeof fetch = fetch): Promise<BedPlayer | null> {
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
    gain.connect(context.destination);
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
