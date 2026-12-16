/**
 * The sample calls' bytes are not sent as a sound file (lib/site/sample-audio.ts): each is XOR-ed with a key that is given for one play, and the page does the same again before it plays. Pure; used on both sides.
 * A deterrent only: whoever can read the page's code can undo it.
 */
export function scramble(bytes: Uint8Array, key: Uint8Array): Uint8Array<ArrayBuffer> {
  const out = new Uint8Array(bytes.length);
  if (key.length === 0) return out;
  for (let i = 0; i < bytes.length; i += 1) out[i] = bytes[i] ^ key[i % key.length] ^ (i % 251);
  return out;
}
