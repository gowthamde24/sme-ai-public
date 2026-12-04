import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { parsePreview, type OptionsPreview } from "@/lib/voice-picker/options";
import { VOICE_ID, type Picker, type PickerLang } from "@/lib/voice-picker/types";
import { parseWithOptions } from "@/lib/voice-picker/with-options";

/**
 * Voice options beside each voice (C1, docs/contracts/voice-options-preview.md, 2 Dec 2026). Under `/v1/tenants/{id}/ai-assistant`:
 *   POST /voices/options-preview  Owner, Admin  {language, voice_id, speed?, volume?, pitch?, variation?, address?, style?}  -> ONE short sample of the real call (about 15 to 25 s, base64 in the answer) + `preview_id`
 *   PUT /voices  {language, voice_id, options, heard: preview_id}  -> the voice list again. 409 `options_not_heard`: press Hear it first. 422 `address_not_saveable`: sir and madam are for listening only.
 * 404 `no_preview` = the part is off here; 429 `rate_limited` = a runaway guard (30 a minute); 503 `preview_unavailable` = the provider cannot speak now.
 */
const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/ai-assistant`;
};

export async function postOptionsPreview(token: string, tenantId: string, body: Record<string, unknown>): Promise<OptionsPreview> {
  const language = body.language;
  const voice = body.voice_id;
  if (typeof language !== "string" || !/^[a-z]{2}$/.test(language) || typeof voice !== "string" || !VOICE_ID.test(voice)) throw new ApiContractError("voice");
  const out = parsePreview(await apiRequest(`${base(tenantId)}/voices/options-preview`, token, { method: "POST", body: JSON.stringify(body) }));
  if (!out) throw new ApiContractError("Unexpected options-preview body.");
  return out;
}

export async function putVoiceWithOptions(token: string, tenantId: string, language: PickerLang, voiceId: string, options: Record<string, unknown>, heard: string): Promise<Picker> {
  if (!VOICE_ID.test(voiceId) || !/^[0-9a-f]{8,64}$/.test(heard)) throw new ApiContractError("voice");
  const out = parseWithOptions(await apiRequest(`${base(tenantId)}/voices`, token, { method: "PUT", body: JSON.stringify({ language, voice_id: voiceId, options, heard }) }));
  if (!out) throw new ApiContractError("Unexpected voice picker response.");
  return out;
}
