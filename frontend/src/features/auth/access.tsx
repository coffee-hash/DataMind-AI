"use client";
import { useState, useSyncExternalStore, type FormEvent } from "react";
import Link from "next/link";
import {
  ArrowRight,
  MailCheck,
  KeyRound,
  UserRoundPlus,
  LockKeyhole,
} from "lucide-react";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/form";
import { Card } from "@/components/ui/primitives";
import { api } from "@/lib/api/client";
import { profile, switchIdentity } from "./session";

const subscribe = () => () => {};
const screens = {
  "sign-in": [
    "Welcome back",
    "Sign in to your private workspace.",
    "Sign in",
    LockKeyhole,
  ],
  register: [
    "Create your account",
    "Keep your projects together in one workspace.",
    "Create account",
    UserRoundPlus,
  ],
  "forgot-password": [
    "Forgot password?",
    "Enter your email to request a reset link.",
    "Send reset link",
    MailCheck,
  ],
  "reset-password": [
    "Set a new password",
    "Choose a new password for your account.",
    "Reset password",
    KeyRound,
  ],
} as const;

export function Access({ mode }: { mode: keyof typeof screens }) {
  const ready = useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
  const [title, hint, submit, Icon] = screens[mode];
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const login = mode === "sign-in",
    register = mode === "register",
    reset = mode === "reset-password";
  async function handle(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const email = String(form.get("email") ?? "").trim(),
      password = String(form.get("password") ?? "");
    setPending(true);
    setError("");
    try {
      if (login || register) {
        if (register)
          await api("/auth/register", profile, "POST", {
            email,
            password,
            name: form.get("name"),
          });
        await api("/auth/login", z.object({ user: profile }), "POST", {
          email,
          password,
        });
        switchIdentity("/projects");
      } else if (reset) {
        const token = new URLSearchParams(location.hash.slice(1)).get("token");
        if (!token)
          throw new Error("Open the complete reset link from your email.");
        await api("/auth/reset-password", z.null(), "POST", {
          token,
          new_password: password,
        });
        history.replaceState(null, "", "/reset-password");
        setMessage("Password updated. Sign in with your new password.");
      } else {
        const result = await api(
          "/auth/forgot-password",
          z.object({ message: z.string() }),
          "POST",
          { email },
        );
        setMessage(
          result.message +
            " In local development, check the backend storage outbox.",
        );
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending(false);
    }
  }
  return (
    <Card className="w-full max-w-[440px] p-7 sm:p-10 shadow-[0_18px_60px_#1638740d]">
      <div className="grid place-items-center size-12 rounded-2xl bg-blue-500/10 text-accent mb-6">
        <Icon />
      </div>
      <h1 className="text-[29px] font-bold tracking-[-.05em]">{title}</h1>
      {message ? (
        <p role="status" className="text-subtle mt-4">
          {message}
        </p>
      ) : (
        <>
          <p className="text-subtle text-sm mt-2 mb-7">{hint}</p>
          <form method="post" onSubmit={handle} className="grid gap-5">
            {register && (
              <Field
                label="Display name"
                name="name"
                autoComplete="name"
                required
                maxLength={80}
                pattern=".*\S.*"
              />
            )}
            {!reset && (
              <Field
                label="Email"
                name="email"
                autoComplete="email"
                type="email"
                required
                maxLength={254}
              />
            )}
            {(register || login || reset) && (
              <Field
                label={reset ? "New password" : "Password"}
                name="password"
                type="password"
                required
                autoComplete={login ? "current-password" : "new-password"}
                minLength={login ? 1 : 12}
                maxLength={128}
                placeholder={login ? "" : "At least 12 characters"}
              />
            )}
            {login && (
              <Link
                href="/forgot-password"
                className="text-sm text-accent font-medium justify-self-end -mt-2"
              >
                Forgot password?
              </Link>
            )}
            {error && (
              <p role="alert" className="text-danger text-sm wrap-anywhere">
                {error}
              </p>
            )}
            <Button size="lg" disabled={!ready || pending}>
              {pending ? "Please wait…" : submit}
              <ArrowRight />
            </Button>
          </form>
        </>
      )}
      <div className="border-t mt-7 pt-5 text-center text-sm text-subtle">
        {login
          ? "New to DataMind AI? "
          : register
            ? "Already have an account? "
            : ""}
        <Link
          className="text-accent font-semibold"
          href={login ? "/register" : "/sign-in"}
        >
          {login ? "Create account" : "Sign in"}
        </Link>
      </div>
    </Card>
  );
}
