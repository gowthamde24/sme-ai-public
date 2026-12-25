# Which language a caller speaks: what the detector really does

## 25 Dec 2026: the detector is saaras:v4 (this replaces the model and the sound set-up below; the word rules below stay)

A real Kannada caller on the Telugu line got 14 Telugu answers. The detector (v3-realtime) said "English" at 0.13 to 0.96 for five of six turns, and the one Kannada turn (0.62) lost to Telugu words the locked recogniser had written.
Measured with 37 one-sentence caller lines (10 te, 10 kn, 10 hi, 7 en) and 24 answers of one to three words from the site's scripted sample calls, telephone sound, cost Rs 9.75. No caller's audio.

| set-up | te | kn | hi | en |
|---|---|---|---|---|
| v3-realtime, auto, sound ends with the caller | 6/10 | 3/10 | 2/10 | 3/3 (4 not connected) |
| v4, auto, sound ends with the caller | 6/10 | 3/10 | 2/10 | 7/7 |
| v4, auto, quiet sent quickly up to 3.3 s | 9/10 | 9/10 | 9/10 | 7/7 |
| v4, auto, as the call's own recogniser with the phone's 350 ms pause | 6/10 | 4/10 | 2/10 | 2/7 |

- v4 decides after about 2.7 to 2.9 s of sound from the first word, quiet included. Before that it answers "English" in Latin letters with NO confidence. Every sentence it gave a confidence for was right. v3 was wrong at up to 0.99.
- The three sentences still undecided began 0.8 to 1.2 s into the clip, so the sound now counts from the first word (`DECIDE_S` = 4.0 s with the 0.6 s lead-in). That exact value was not measured.
- The answer is there 0.25 to 0.55 s after the caller's last sound.
- Short turns alone: names are named English up to 1.0, "Thank you जी" Punjabi 0.99, "సరే, thank you" Kannada 0.97. So the words must still count. Two or three short turns joined together were named rightly every time (39 of 39).
- In the second half of a run with four connections at once, 36 of 63 short and joined listenings ended without an answer; the same 36 one at a time all worked. The service's reason was not recorded (perhaps a limit on connections). Watch `silent` and `failed` in `phone_language_ear` when several calls run at once.
- The call's own recogniser stays on the call's language: in auto it would write every short Telugu answer in Latin letters.

Rules that changed: one decided sentence of 3 or more counted words in te, kn or hi moves the call also when the locked recogniser translated it into clear Telugu (a dialect word still holds it); English alone needs 5 counted words, else two turns;
once the caller has spoken Telugu, any other language needs two turns; back to the line's language takes a sentence of 3 counted words, two short turns, or asking. Turns that decide nothing do not use up `TELEPHONY_LANGUAGE_LISTEN_TURNS`; at most 20 turns and 150 s of sound a call (Rs 1.25).
A late answer moves the call at the caller's next turn. Not measured: real callers, noise, two people talking.

Review of 25 Dec 2026, what changed:
- Joined sound only says which language is spoken; its words are never read as the caller's (an earlier "call me", heard again with "all right", took a "do not call me" back). When a "do not call me" is in joined words, that turn is heard once more by itself; of the joined words only a clear "do not call me" within ONE turn's words is kept, as an unsure one that is asked about ("I want nothing" + "tell me the phone number" is no refusal; where the turns end is counted off in words). After a refusal, a "please call me" or a language named, nothing said before is heard again. While "shall we not call you again?" is open, nothing is joined.
- A reply waits for the second ear at most 0.5 s a turn in all.
- Connections: Sarvam limits new connections per account (smallest plan 150 a minute, bursts less; how many are open at once is not limited in the docs). The ear opens only when this process opened no other recogniser connection in the last 0.3 s and fewer than 90 in the last minute; it waits up to 1 s for such a moment, then leaves the turn out (`gave_way`). Staging or another process on the same account is not seen.
- `phone_language_ear` also has `no_answer=` (the service ended without a final) and `closed=` (its close codes, "1003:2" is a refused connection; numbers only), `no_speech=` (how many of `no_answer` had no speech in them for the service; the others had speech but no words) and `slowest_ms=`.
- How long the ear really takes: `ear_after_ms=` in `phone_language_turn` (from the end of the caller's turn to its answer; `-`: it did not listen, or never finished), and `open_wait_ms=` (how long it waited for a free moment to connect). Never read it from the time of the line: for a late turn the line is written only when the NEXT turn is over (25 Dec 2026, first real call: 17 of 20 late, lines 0.2 to 3.6 s after the reply, and nothing was wrong). Above 500 a switch can come a reply later.

The call's own recogniser is refused or breaks (phone and practice calls):
- It is tried again after 0.3 s and 0.6 s, each with up to 0.2 s more by chance; the caller's last 8 s of sound go to the next connection. Three failures in a row end the call. Log: `conversation_stt_retry`.
- When only the rest of a sentence could not be heard, the words already understood are answered (`conversation_stt_rest_not_heard`).
- Known, not solved: the kept sound goes out in one burst, so after TWO refusals the start of a quick second sentence can be cut. (Before, all of it was lost.)

## Until 25 Dec 2026

`app/telephony/language_ear.py`, `TELEPHONY_LANGUAGE_LISTEN_TURNS` (off by default). Measured on 23 Dec 2026 against Sarvam's realtime speech to text with the scripted October comparison clips (six per language, 1.9 to 3.5 s, typed references; no caller's audio). "Telephone sound" is 300 to 3400 Hz, 8 kHz A-law, through the call's own decoder.

**First set-up: `language_code=auto`, the call's short pause rule (300 to 420 ms).** Right language out of six:

| spoken | telephone | clean | confidence when right (telephone) | when wrong (telephone) |
|---|---|---|---|---|
| English | 6 | 6 | 0.97 to 1.00 | none |
| Telugu | 2 | 2 | 0.88, 0.95 | 0.35 to 0.69 (clean: up to 0.84) |
| Kannada | 3 | 3 | 0.83 to 0.97 | 0.30 to 0.59 |
| Hindi | 1 | 1 | 0.96 | 0.40 to 0.77 |

Every wrong answer was "English", written in Latin letters, and all came from clips of 2.7 s or less. No Telugu clip was taken for Kannada or the reverse. `stream_type` and `mode` changed nothing. `saaras:v4` gave the same languages and **no confidence at all**, so the detector stays on `saaras:v3-realtime` whatever model the calls use.

**Set-up in use: a pause of 1000 ms for the detector, and Sarvam's `end` message when the call's own recogniser has finished the turn.** All 24 Telugu, Kannada, Hindi and English clips, telephone sound, through the real code on a Telugu line:

| spoken | right | confidence |
|---|---|---|
| Telugu | 6 of 6 | 0.88 to 0.96 |
| Kannada | 6 of 6 | 0.72 to 0.97 |
| Hindi | 6 of 6 | 0.95 to 0.97 |
| English | 6 of 6 | 0.95 to 1.00 |

As nine calls of two turns (Kannada, Hindi, English), eight switched at the second answer. One English call did not: its second sentence had none of the small words the rule asks for.

A Telugu caller who must not switch, 36 turns, **no switch**:

| sound | heard as |
|---|---|
| the six Telugu clips with street noise, and with a quiet Hindi voice behind them | Telugu 12 of 12, 0.87 to 0.97 |
| made speech, two voices: price, WhatsApp and payment questions full of English product words | Telugu 6 of 6, 0.67 to 0.84 |
| made speech: a list of English product words only | English 4 of 4, 0.97 to 0.98 |
| made speech: "hello", "ok", two names, ten digits in English | English 10 of 10, 0.52 to 1.00 |
| made speech: ten digits in Telugu | Telugu 4 of 4, 0.92 to 0.98 |

So for names, numbers and product words the confidence does not protect a Telugu call; the rule about small words does.

| | |
|---|---|
| Limit for Telugu, Kannada, Hindi | 0.6 (lowest right answer 0.67; a wrong one never named an Indian language) |
| Limit for English | 0.9 (right from 0.95; the first set-up was wrong up to 0.84) |
| Detector ready after the call's own words | 196 to 445 ms, mostly about 300 ms |
| So a reply waits | 0 ms, except while a run of another language is open: 239 to 421 ms measured, 500 ms at most |

Not measured: real callers, loud noise, two people talking at once, one- and two-word turns in Kannada or Hindi.

Repeat it with `scripts/call_language_check.py` (paid, prints the cost first).

## 24 Dec 2026: a real Kannada call on the Telugu line, and what changed

A friend of the owner called the Telugu line in Kannada (4 caller turns). The ear named 2 turns surely and 2 unsurely and never switched. The model answered in Kannada 3 of 5 times, and each Kannada reply was spoken by the Kannada voice (the reply path picks the voice per piece by its script), but the call stayed Telugu: its recogniser (Kannada written in Telugu letters), its listening sounds ("అవునా"), its rules and summary. RC-LANG-1's stop rule set the ear back to 0.

Changed (the language behaviour only while `TELEPHONY_LANGUAGE_LISTEN_TURNS` is above 0; with 0 a call behaves as before. Always on: the `listening_held` field (0) in `phone_call_numbers`, `line_language` in the talk-training answers, and a practice call without a language starting in the line's language):

| | |
|---|---|
| The reply's own script | the FIRST piece of a reply, before it is spoken: 12 or more Indian letters, 85 % one script (te, kn, hi), not the call's language, and the caller backed it since the last switch (the ear named that language in one of the last two turns at 0.4 or more, or a recogniser locked to ANOTHER language wrote 8 or more of its letters and a quarter of the turn's Indian letters in one of the last two turns); the script is read over the first 3 pieces, and the reply's script-less pieces (digits) take its voice -> the call moves there right after that reply (`why=reply_script_ear` / `reply_script_letters`). English never moves a call this way. |
| Unsure turns | named in the language of a run that a SURE turn opened, at 0.4 or more, with words that count: they carry the run on, two of them count as one sure turn. They never start a run (four unsure Kannada turns leave a Telugu call Telugu). |
| One clear turn | one turn of 3 or more counted words at 0.8 or more in te, kn or hi switches alone (`why=heard_one`); 0.6 to 0.8 needs two turns; English never alone. Counted words: all but greetings, fillers, numbers and shared loan words (silk, colour, rate…); fewer than 4 still need a small word or verb ending (three names do not count). Short "en" readings (unsure, or no English words) are no evidence: they neither break nor carry a run. |
| Listening sounds | none in the call's language, while the ear listens: during the caller's first turn, after a turn named another of our Indian languages at 0.4 or more, or after two English sentences at 0.8 or more (`listening_held`). |
| After a switch | what was heard before it backs nothing; letters a recogniser locked to a language writes are never evidence for it; the ear listens again at most twice per call; a reply switches only if some of it was played and the call is still on. |
| Log | one `phone_language_turn n= said= conf= words= own_words= result= run= weak=` per listened turn (codes and numbers only); `phone_language_ear practice=1 ...` at the end of a practice call too. |
| Words in the call's letters | Hindi and Kannada words the locked recogniser writes in Telugu letters (చాహియే, ఎష్టు) and the other way round: the table is `app/telephony/language_signs.py`. One strong word, two weak ones, or a weak one with a detector that heard something else, count as one turn of that language (`result=words`; two in a row switch, `why=words_turns`). A sentence of 3 words with two of them, one strong, switches alone (`why=words_one`), only before the caller has said anything in the line's language. One clear word of the call's own language in the turn, or a detector that is sure, and the words count for nothing. |
| Asking by name | the "in" may stand as a word of its own ("Telugu ಅಲ್ಲಿ ಮಾತಾಡಿ", "Kannada లో చెప్పండి", "Telugu में बताइए"); a language that is only named or refused ("హిందీ లో పుస్తకాలు ఉన్నాయా", "I can't speak Telugu") is not asked for. Asking for the language the call already speaks throws away a late switch (24 Dec 2026). |
| "I will speak Telugu now" | the assistant may say so only when it is true: the caller named that language in this turn, or was heard speaking it, and then the call moves there after the reply (`why=reply_says`). Else the sentence is left out (`phone_language_unsaid`). |
| When in doubt | the call stays in the line's language; a Hindi caller understood one turn later is the smaller harm (review, 24 Dec 2026). Weak words alone (ఎష్టు, కిత్నా) never move a call: one turn of the two needs a strong word or a sure detector. The caller's own clear Telugu (a dialect word, or two clear words) ends the count, whatever the detector says; only exception: exactly two clear words without dialect, when the turn before was surely that language, the detector is at 0.8 or more again and the caller has spoken no clear Telugu before (call jkn-07). |
| English translated by the recogniser | the recogniser locked to Telugu translates whole English sentences ("Hi, can I come to the shop tomorrow morning" became "హాయ్, నేను అటు మొన్న రోజు షాప్ కి వెళ్ళవచ్చు"), so its Telugu words are not the caller's (gate D, jen-02, 25 Dec 2026). Up to two clear Telugu words, none of them dialect or an everyday shop word (ధర, చీర, ఎంత, రేపు: the translation keeps such nouns English) or politeness (అండీ, గారు), do not end the count when the detector says English at 0.97 or more with 5 counted words or more, all of them English, and has not surely heard Telugu in this call, and no earlier turn was surely Telugu with such a word in it. Only on a Telugu line. The turn counts as one; English still needs two. Known limits: a Telugu caller whose sentences have two clear words and none of those ("షాప్ ఎక్కడ ఉంది", "నాకు తెలియదు") is moved to English when the detector hears English that surely twice, most likely because a television or a second person speaks real English at the same time; a translation with three clear Telugu words or an everyday shop word still holds the call in Telugu, and Kannada and Hindi have no such exception (border Telugu is heard as those just as surely; a Hindi sentence written in clean Telugu, jhi-09, stays Telugu). |
| Short callers | (25 Dec 2026, gate D, jkn-11: "ಸಾರ್, ಆರು ಗಂಟೆಗೆ ಬರಬಹುದಾ", then only "ok" and "bye") two counted words are enough for one turn alone (`why=heard_short`) when the detector says Kannada or Hindi at 0.8 or more and a form no Telugu speaker uses stands BOTH in what the detector wrote and in the call's own words (బరబహుదా, మాడ్తీరా, ఇరుత్తా, చాహియే, సక్తి హూ: `language_signs.only`). Only on a Telugu line, before the caller has spoken Telugu, and with no clear Telugu word but a number beside it. ಬೇಕು, ಎಷ್ಟು, ಹೇಳಿ and ಇದೆಯಾ are not such forms: border Telugu has them or sounds like them, so "ಸೀರೆ ಇದೆಯಾ" alone still needs a second turn. |
| Hindi named English | (25 Dec 2026, gate D, jhi-10: "मैडम, छह बजे आ सकती हूँ" was named English at 0.96) two clear Hindi words in Telugu letters ("బజే", and "సక్తి హూ" side by side) make the turn Hindi on a Telugu line however sure the detector is of English, and it never opens an English run (`result=words` or `why=words_one`). One such word alone, or one clear Telugu word beside them, changes nothing. సక్తి counts only before హూ ("సక్తి హై స్కూల్" is a school), and హై after a verb only at the end of the sentence ("కర్తా హై వే పక్కన"). |
| Kannada translated by the recogniser | known limit (25 Dec 2026, gate D, jkn-13): "ಹಲೋ, ಎರಡು ಮೀಟರ್ ಬ್ಲೌಸ್ ಬಟ್ಟೆ ಎಷ್ಟಾಗುತ್ತೆ" was written in clean Telugu ("... ఎంత అవుతుంది"), so the call stays Telugu however sure the detector is of Kannada. Nothing in the texts tells it from a Telugu caller beside a Kannada television. Counting it as one Kannada turn was tried: it moved scripted Telugu calls with such a television in their first two turns. The caller can ask for Kannada by name. |
| A late switch and clear Telugu | (25 Dec 2026) when the detector's late answer to the turn before would move a Telugu call, but the caller now says clear Telugu (a dialect word or two clear words), the call stays and the count ends. Asking for a language by name still works. Known limit, accepted (Telugu comes first): a Kannada, Hindi or English caller whose first answer is late and whose next line the recogniser translates into clear Telugu is moved later or stays Telugu; asking by name works at once. |
| Dialect | words of Rayalaseema Telugu are `DIALECT` in `app/telephony/language_signs.py` (మాకి, ఐతాది, యాడ, సెప్పు ...; సీరె, అంగడి, సామీ and ఏడ decide nothing, Kannada callers say them too): one of them makes the sentence Telugu. A word the owner names is added there. |
| Way back | one clear Telugu word a turn in Hindi or Kannada letters (नाकु, चीर, ಚೀರ, ರೇಪು), two turns in a row, or two in one sentence, brings the call home; against a detector that is sure of the other language it takes two turns in a row with two strong words each. |
| Refusing a language | only "not / do not speak, know, understand" directly at its name; the other language named is taken ("నాకు హిందీ రాదు తెలుగులో చెప్పండి"). An item behind the name ("కన్నడ చీరలు") asks for nothing. Of two languages named, the one directly at "speak" is taken ("why are you speaking Hindi, speak Telugu"). |
| "I'll speak Telugu now" | said by the model though the call speaks something else: only that clause is left out, the price behind it is spoken; "sorry, say that again?" at most once in a call. |
| Answers in the wrong language | `phone_language_replies replies= language_note= other_script= other_script_after_switch= unsaid= notes_cut= thoughts_cut=` at the end of every call (`practice=1` for a practice call), also with the ear off: numbers only. `language_note` is how many requests carried the call's language after a switch (0 on a call that never switched), `other_script` how many answers the model wrote in another language's letters than the call's, `notes_cut` how often it repeated a note of ours (never spoken: `owner_note.unspoken`), `thoughts_cut` how many sentences of its own notes were left out ("Caller is asking in Hindi, so I reply in Hindi": `app/conversation/own_thoughts.py`; nothing left: the model is asked once more, then "I will ask the owner"). |
| English notes before a Telugu, Hindi or Kannada answer | (25 Dec 2026, gate D, jkn-04: the model spoke its notes) in a phone call in one of these languages, whole plain English sentences ("Also we don't stitch blouses ourselves.") that stand BEFORE the first words in an Indian script are not spoken and count in `thoughts_cut`. Names, items, prices, dates and opening days without a verb stay, and so does English after the answer. A reply that is English to its end is spoken unchanged, but it starts only when the model has finished writing it, because until then the answer may still follow. In English calls only "so I should say I'll / that ..." and "keep to two short sentences" go, besides the older list in `app/conversation/own_thoughts.py`. A true English sentence in front of the answer ("We are open on Monday. ...") is lost. |
| After a switch | the lines the code adds ("anything else?", the goodbye) are in the call's new language, and a bare "okay" of the model in the old one is not spoken. The call's language is also written behind the caller's last words for the model (`owner_note.with_language`, that one request only). |
| A slow detector | the same end-of-call line counts `late` (the detector had not finished when the reply was decided: nearly EVERY listened turn of a Telugu call, because its replies never wait; that turn counts with the next one) and `lost` (still not finished at the end of the next turn: it decided nothing). `lost` above 0 in many calls: the server or the detector is too slow, and callers stay in the wrong language. `failed`: how often the detector was refused or broke; `again`: how often it was tried again (from the caller's next turn on, at most twice per call, never waited for). `failed=3 again=2`: off for the rest of that call. |
| Practice | GET talk-training has `line_language` (the language incoming calls start in; null without a phone side); a practice call that names no language starts there. |

Second review and the fresh set (24 Dec, later):

| | |
|---|---|
| One clear turn | only until a SURE turn in the line's own language was heard in the call (a television or another person after the caller's own Telugu needs two clear turns or a request), and only with one small word or verb ending of the language in it (names, saree names, numbers and blouse/border/matching words never switch alone). Counting every word stays for the two-turn rule. |
| A late detector answer | weighed together with the caller's next turn: if that turn is surely the call's language the late switch is dropped (`result=late_dropped`); else the turn is logged (`after_late`). |
| Coming back | one sure turn in the line's language switches back (`why=heard_home`), and asking works in more words ("తెలుగు లో చెప్పండి", "ತೆಲುಗಲ್ಲಿ ಮಾತಾಡಿ", "तेलुगू"). Away from the line's language only turns with two or more words use up a listening turn; at most 20 turns are listened to per call. |
| Limits | a run survives at most two short "en" readings in a row; at most 4 switches by hearing per call (a request, and coming back, always work). |
| Accepted for now | the first reply is usually still in the line's language: the detector's answer for the first turn mostly arrives after that reply has begun, so the switch comes before the second reply. |

Third review (24 Dec, later): "tell" words (చెప్పండి, ಹೇಳಿ, बताइए) ask for a language only in the "in" form with nothing else asked ("తెలుగు లో చెప్పండి" is a request, "హిందీ ట్యూషన్ ఫీజు ఎంత చెప్పండి" is not); away from the line's language a turn uses up listening only when the detector was sure of the call's current language; coming back by one turn needs a small word or verb ending of the line's language, or two counted words at 0.8 (else two turns); a late switch is dropped only for a current turn with counted words, never a request, and a dropped one does not count towards the 4. With the setting at 0 the names list still works through the letter rule ("तेलुगू में", "ತೆಲುಗಲ್ಲಿ"). After the listening turns are used up, a second person speaking Kannada must ask by name.

Fourth check (24 Dec, evening): while away from the line's language, two sure turns of it in a row whose words include an everyday word, a small word or a verb ending of it ("చీర ధర", then "పట్టు చీర") bring the call home; a late switch loses to one such turn; a name or a place never counts (a Kannada caller giving name, then place, stays in Kannada). The "in" written onto the name with another word ("తెలుగులో ధర చెప్పండి", "ಕನ್ನಡದಲ್ಲಿ ಬೆಲೆ ಹೇಳಿ") is a request.

Kept as before (owner decisions 24 Dec): "మీరు కన్నడ మాట్లాడతారా?" is a request and switches at once; two turns of three or more Devanagari words switch to Hindi.

Before asking people again: the phone-sound check with synthetic voices on staging (call-quality gate D).
