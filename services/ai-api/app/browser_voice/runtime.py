"""The browser voice as the deployment configured it (job DV). Kept apart from routes.py so the Runtime (app/auth/deps.py) can name it without a circular import."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

import httpx

from app.browser_voice.free_talk import FreeTalk
from app.browser_voice.limits import Ledger, Limits
from app.browser_voice.llm import ASK_MODEL
from app.conversation.fallback import EngineFactory
from app.conversation.fillers import FillerBank
from app.conversation.parts import StreamingLlm
from app.conversation.providers import AnthropicStream, SarvamChatStream
from app.conversation.voices import VoiceConfig

# 14 Dec 2026 (owner's decision): the live talk's quick spoken reply may use up to 700 tokens (was 400, shared with the phone, which keeps 400): Telugu costs several tokens a word and a long spoken answer ended
# mid-sentence. Cost: only the tokens the model writes are paid (the spoken limit is still 420 characters): at most 300 more output tokens a turn, about Rs 0.014 at Rs 45 a million.
LIVE_TALK_REPLY_MAX_TOKENS = 700


@dataclass
class BrowserVoice:
    """The browser voice as the deployment configured it (None in the Runtime = the feature is off)."""

    config: VoiceConfig
    factory: EngineFactory
    sarvam_key: str
    anthropic_key: str | None
    fast_model: str
    turn_model: str  # "claude" | "sarvam"
    limits: Limits
    ledger: Ledger
    allowed_origins: tuple[str, ...]
    client: httpx.AsyncClient
    stt_modes: dict[str, str] = field(default_factory=dict)  # what the recogniser writes per language (routes.STT_MODES unless the deployment overrides it)
    stt_model: str = "saaras:v3-realtime"  # the realtime recogniser (settings STT_REALTIME_MODEL)
    stt_word_hints: bool = False  # phone and practice calls: the recognisers are told the business's words, on saaras:v3-realtime only (settings STT_WORD_HINTS)
    stt_phone_request: str = "today"  # calls over an 8 kHz telephone line only: today | v4-line-codemix (settings STT_PHONE_REQUEST)
    fillers: FillerBank | None = None  # the pre-rendered 'one moment' lines per catalogue voice (data/fillers/)
    fast_smalltalk: bool = True  # casual turns on the fast tier, written into the same thread (owner decision, 31 Oct 2026)
    input_micros_per_mtok: int = 0   # what the fast model costs (settings LLM_INPUT/OUTPUT_MICROS_PER_MTOK): the day's cap sees the fast turns
    output_micros_per_mtok: int = 0
    # owner, 6 Nov 2026: "Don't spend Cartesia credits on anything except real test calls until I say so". Live talk speaks with the fallback (Sarvam Bulbul) unless VOICE_TALK_PRIMARY is on.
    talk_primary: bool = False
    payer_day_seconds: int = 0   # a longer talking day for a workspace that has topped up (app/spend_limits.py); 0: the free day
    free_day_seconds: int = 0   # a shorter talking day for a free workspace (app/spend_limits.py); 0: none
    free_talk: FreeTalk | None = None   # the free minutes of a person over all their workspaces, and of the whole platform; None: no free day is set
    exempt_tenants: frozenset[uuid.UUID] = frozenset()
    limited_plans: frozenset[str] = frozenset()   # SPEND_LIMIT_PLANS; empty: every plan

    def fast_llm(self) -> StreamingLlm:
        if self.turn_model == "sarvam":
            return SarvamChatStream(self.sarvam_key, max_tokens=LIVE_TALK_REPLY_MAX_TOKENS, client=self.client)
        return AnthropicStream(self.anthropic_key or "", max_tokens=LIVE_TALK_REPLY_MAX_TOKENS, client=self.client)

    def model_ids(self) -> dict[str, str]:
        return {"fast": "sarvam-105b" if self.turn_model == "sarvam" else self.fast_model, "strong": ASK_MODEL}
