"use client";

import { useRouter } from "next/navigation";
import { useId, useState, useTransition } from "react";

import { alertBox, btnMain, fieldHelp, fieldLabel, fieldInput, fieldTextarea, formStack, okBox } from "@/components/v2/app/ui";
import type { HelpAnswer } from "@/app/app/tenants/[tenantId]/help/help-actions";

/** The send button WITHOUT the read-only mark: "Get help" works while a workspace is read-only (docs/contracts/help-tickets.md). */
const sendBtn = btnMain.replace("write-ctl ", "");
export type HelpFormWords = { topic: string; topics: { value: string; label: string }[]; message: string; hint: string; send: string; sending: string; sent: string; errors: Record<string, string> };

/** "Write a new question": the topic, the words, Send. A good answer opens the new question. */
export function NewHelpForm({ words, action, base }: { words: HelpFormWords; action: (topic: string, message: string) => Promise<HelpAnswer>; base: string }) {
  const id = useId();
  const router = useRouter();
  const [topic, setTopic] = useState(words.topics[0]?.value ?? "other");
  const [message, setMessage] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [pending, start] = useTransition();
  return (
    <form
      className={formStack}
      data-part="help-new"
      onSubmit={(e) => {
        e.preventDefault();
        setProblem(null);
        start(async () => {
          const out = await action(topic, message).catch(() => ({ ok: false as const, error: "down" as const }));
          if (out.ok) router.push(`${base}/help/requests/${out.id}`);
          else setProblem(words.errors[out.error] ?? words.errors.down);
        });
      }}
    >
      <div>
        <label htmlFor={`${id}-topic`} className={fieldLabel}>{words.topic}</label>
        <select id={`${id}-topic`} value={topic} onChange={(e) => setTopic(e.target.value)} className={fieldInput}>
          {words.topics.map((x) => (
            <option key={x.value} value={x.value}>{x.label}</option>
          ))}
        </select>
      </div>
      <Box id={id} words={words} message={message} setMessage={setMessage} />
      {problem ? <p role="alert" className={`${alertBox} m-0`}>{problem}</p> : null}
      <button type="submit" disabled={pending} className={`${sendBtn} self-start`}>{pending ? words.sending : words.send}</button>
    </form>
  );
}

/** "Write again" on an open or answered question. */
export function HelpReplyForm({ words, action }: { words: HelpFormWords; action: (message: string) => Promise<HelpAnswer> }) {
  const id = useId();
  const router = useRouter();
  const [message, setMessage] = useState("");
  const [line, setLine] = useState<{ text: string; ok: boolean } | null>(null);
  const [pending, start] = useTransition();
  return (
    <form
      className={formStack}
      data-part="help-reply"
      onSubmit={(e) => {
        e.preventDefault();
        setLine(null);
        start(async () => {
          const out = await action(message).catch(() => ({ ok: false as const, error: "down" as const }));
          if (out.ok) {
            setMessage("");
            setLine({ text: words.sent, ok: true });
            router.refresh();
          } else setLine({ text: words.errors[out.error] ?? words.errors.down, ok: false });
        });
      }}
    >
      <Box id={id} words={words} message={message} setMessage={setMessage} />
      {line ? <p role={line.ok ? "status" : "alert"} className={`${line.ok ? okBox : alertBox} m-0`}>{line.text}</p> : null}
      <button type="submit" disabled={pending} className={`${sendBtn} self-start`}>{pending ? words.sending : words.send}</button>
    </form>
  );
}

function Box({ id, words, message, setMessage }: { id: string; words: HelpFormWords; message: string; setMessage: (v: string) => void }) {
  return (
    <div>
      <label htmlFor={`${id}-msg`} className={fieldLabel}>{words.message}</label>
      <textarea id={`${id}-msg`} value={message} onChange={(e) => setMessage(e.target.value)} maxLength={1000} rows={5} required aria-describedby={`${id}-hint`} className={fieldTextarea} />
      <p id={`${id}-hint`} className={fieldHelp}>{words.hint}</p>
    </div>
  );
}
