/**
 * Every group of words the live talk view (components/v2/app/ds/talk) needs. A screen that draws it passes these to `wordsFor`, or its raw keys show on the screen: the Calls page and My assistant had left out
 * `tv6.talk.`, so the jump button of a practice call read "tv6.talk.new" and screen readers heard "tv6.talk.you" (the owner's practice call, 30 Nov 2026). i18n/talk-words.test.ts keeps this list whole.
 */
export const TALK_WORDS = ["dst.", "bv.chat.plan.", "bv.chat.state.", "bv.chat.err.", "bv.end.", "bv.live.", "tv6.talk.", "pc.skip", "pc.block."] as const;
