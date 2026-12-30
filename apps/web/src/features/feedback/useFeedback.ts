import { useRef, useState, type FormEvent } from "react";
import { ApiError } from "../../shared/api/client";
import type { components } from "../../api/generated/types";
import { submitFeedback } from "./api";
import {
  type Input,
  type Kind,
  type Area,
  categories,
  blank,
  feedbackInput,
} from "./form";

export function useFeedback(me: components["schemas"]["Profile"]) {
  const [kind, select] = useState<Kind>("opinion");
  const [rating, rate] = useState(0);
  const [area, locate] = useState<Area | "">("");
  const [drafts, setDrafts] = useState(blank);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState("");
  const submitting = useRef(false);
  const attempts = useRef<Partial<Record<Kind, Input>>>({});
  const form = categories[kind];
  const missingArea = kind === "problem" && !area;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    if (missingArea) {
      setError("Избери категория за проблема.");
      event.currentTarget.querySelector("select")?.focus();
      return;
    }
    const message = drafts[kind].trim();
    if (!message && !(kind === "opinion" && rating)) {
      setError(form.empty);
      event.currentTarget.querySelector("textarea")?.focus();
      return;
    }
    if (!me.email || !me.gender) {
      setError("Попълни профила си, за да изпратиш отзива.");
      return;
    }
    if (!me.email_verified) {
      setError("Потвърди имейла си в „Моят профил“, за да изпратиш отзива.");
      return;
    }
    const input = feedbackInput(
      { kind, message, rating, area },
      attempts.current[kind],
    );
    attempts.current[kind] = input;
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      await submitFeedback(input);
      attempts.current = {};
      setDrafts(blank);
      rate(0);
      locate("");
      select("opinion");
      setSent(form.success);
    } catch (e) {
      setError(
        e instanceof ApiError
          ? e.message
          : "Не успяхме да изпратим отзива. Опитай отново.",
      );
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  return {
    kind,
    select,
    rating,
    rate,
    area,
    locate,
    drafts,
    setDrafts,
    busy,
    error,
    setError,
    sent,
    setSent,
    form,
    missingArea,
    submit,
  };
}
