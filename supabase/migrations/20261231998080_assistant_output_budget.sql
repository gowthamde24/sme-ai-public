-- 14 Dec 2026: the owner's Telugu question "show me some contacts" ended in "I could not finish": the assistant's reply tool call was CUT OFF by the output cap (stop=max_tokens; 1,400 tokens), and the repair call never
-- ran because the run's whole output budget (3,000 tokens) had no room for a third call. Indian scripts cost several times the tokens of English. The per-call cap of Indian languages goes to 2,400 (3,000 for the repair of
-- a cut-off reply) in the API, and the run's output budget of the assistant goes from 3,000 to 9,000 here, so three calls always fit (2,400 + 2,400 + 3,000 = 7,800).
-- Cost ceiling per run, worst case: 9,000 output tokens at Rs 45 a million = Rs 0.41, plus the input of three calls (about Rs 0.15): under the run's own cost cap (max_cost_micros = 1,000,000 = Rs 1) and the workspace's daily cap.
-- Additive (one number). Way back: update public.agent_definitions set max_output_tokens = 3000 where agent_name = 'assistant';
update public.agent_definitions set max_output_tokens = 9000 where agent_name = 'assistant' and max_output_tokens < 9000;
