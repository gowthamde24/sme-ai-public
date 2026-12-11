/**
 * One shared player for the sample cards, on Web Audio: there is no audio element and no address to copy or download. iPhone Safari only lets sound start from a tap, so `unlock` is called inside the tap, before anything is fetched;
 * it also asks the phone to play like a media player, so the silent switch does not mute a call the person pressed Play on.
 */
type Ctor = typeof AudioContext;
type Session = { type?: string };

export type SamplePlayer = {
  /** call inside the tap */
  unlock(): boolean;
  /** play from `offset` seconds; false when the browser cannot decode or start it */
  play(bytes: ArrayBuffer | AudioBuffer, offset: number, onEnd: () => void): Promise<AudioBuffer | null>;
  /** stop and say how far it got */
  stop(): number;
  position(): number;
  close(): void;
};

export function createSamplePlayer(): SamplePlayer {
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
      context ??= new Make();
      if (context.state !== "running") void context.resume().catch(() => undefined);
      return true;
    },
    async play(bytes, offset, onEnd) {
      const c = context;
      if (!c) return null;
      const buffer = bytes instanceof ArrayBuffer ? await c.decodeAudioData(bytes) : bytes;
      if (context !== c) return null; // closed while decoding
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
