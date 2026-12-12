/**
 * One shared player for the sample cards, on Web Audio: there is no audio element and no address to copy or download. iPhone Safari only lets sound start from a tap, so `unlock` is called inside the tap, before anything is fetched;
 * it also asks the phone to play like a media player (iOS 16.4 on), so the silent switch does not mute a call the person pressed Play on; an older iPhone cannot be asked, so the page says to turn silent mode off.
 */
type Ctor = typeof AudioContext;
type Session = { type?: string };

export type SamplePlayer = {
  /** call inside the tap */
  unlock(): boolean;
  /** play from `offset` seconds; null when nothing was started: it could not be decoded, or `wanted` said another press came while it was decoding */
  play(bytes: ArrayBuffer | AudioBuffer, offset: number, onEnd: () => void, wanted: () => boolean): Promise<AudioBuffer | null>;
  /** stop and say how far it got */
  stop(): number;
  position(): number;
  close(): void;
};

/** Both forms of decodeAudioData: iPhones before iOS 14.5 only call back. */
const decode = (context: AudioContext, data: ArrayBuffer): Promise<AudioBuffer> =>
  new Promise((resolve, reject) => {
    context.decodeAudioData(data, resolve, reject)?.catch(reject);
  });

/** Does this phone need telling to leave silent mode: an iPhone or iPad whose browser cannot be asked to play as media. */
export function silentModeMayMute(): boolean {
  const n = navigator as Navigator & { audioSession?: Session };
  if (n.audioSession) return false;
  return /iP(hone|ad|od)/.test(n.userAgent) || (/Macintosh/.test(n.userAgent) && n.maxTouchPoints > 1);
}

/** `onPause` is told when the device stopped the sound itself (a phone call, another app): the place is kept. */
export function createSamplePlayer(onPause: (at: number) => void = () => undefined): SamplePlayer {
  let context: AudioContext | null = null;
  let source: AudioBufferSourceNode | null = null;
  let startedAt = 0;
  let from = 0;
  const position = () => (source && context ? Math.min(from + (context.currentTime - startedAt), source.buffer?.duration ?? 0) : from);
  const stop = () => {
    const at = position();
    if (source) {
      source.onended = null;
      try { source.stop(); } catch { /* never started */ }
      source.disconnect();
      source = null;
    }
    from = at;
    return at;
  };
  return {
    unlock() {
      const w = window as unknown as { AudioContext?: Ctor; webkitAudioContext?: Ctor };
      const Make = w.AudioContext ?? w.webkitAudioContext;
      if (!Make) return false;
      const session = (navigator as unknown as { audioSession?: Session }).audioSession;
      if (session) session.type = "playback";
      if (!context) {
        const made = new Make();
        made.onstatechange = () => {
          if (context === made && source && made.state !== "running") onPause(stop());
        };
        context = made;
      }
      if (context.state !== "running") void context.resume().catch(() => undefined);
      // one silent sample started inside the tap: what opens the sound on iPhone Safari
      const silent = context.createBufferSource();
      silent.buffer = context.createBuffer(1, 1, context.sampleRate);
      silent.connect(context.destination);
      silent.start(0);
      return true;
    },
    async play(bytes, offset, onEnd, wanted) {
      const c = context;
      if (!c) return null;
      const buffer = bytes instanceof ArrayBuffer ? await decode(c, bytes) : bytes;
      // checked with no wait left before the start: a slower, older press must not stop what a newer one started
      if (context !== c || !wanted()) return null;
      stop();
      const next = c.createBufferSource();
      next.buffer = buffer;
      next.connect(c.destination);
      next.onended = () => { source = null; from = 0; onEnd(); };
      from = offset < buffer.duration ? offset : 0;
      startedAt = c.currentTime;
      next.start(0, from);
      source = next;
      return buffer;
    },
    stop,
    position,
    close() {
      stop();
      void context?.close().catch(() => undefined);
      context = null;
    },
  };
}
