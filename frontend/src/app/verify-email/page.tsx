"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { authApi } from "@/features/auth/api";
import { useAuth } from "@/lib/auth";
import { Alert, ButtonLink, Loading } from "@/components/ui";
import AuthCard from "@/components/shell/AuthCard";
import { errorMessage, refreshUnverifiedSession } from "@/lib/api";
import type { User } from "@/types";

type VerifyState = { status: "loading" } | { status: "done"; user: User } | { status: "error"; error: string };

function Verify() {
  const token = useSearchParams().get("token");
  const { user } = useAuth();
  const [state, setState] = useState<VerifyState>({ status: "loading" });
  const request = useRef<{ token: string; result: Promise<User> } | null>(null);

  useEffect(() => {
    if (!token) {
      setState({ status: "error", error: "Liên kết thiếu mã xác thực. Mở lại liên kết trong email." });
      return;
    }
    // Link chỉ dùng một lần, kể cả khi React chạy lại effect trong Strict Mode.
    if (request.current?.token !== token) {
      request.current = { token, result: authApi.verifyEmail(token) };
    }
    let active = true;
    setState({ status: "loading" });
    request.current.result
      .then(async (verified) => {
        if (!active) return;
        await refreshUnverifiedSession(verified.id).catch(() => false);
        if (active) setState({ status: "done", user: verified });
      })
      .catch((e) => {
        if (active) setState({ status: "error", error: errorMessage(e) });
      });
    return () => { active = false; };
  }, [token]);

  return (
    <AuthCard title="Xác thực email">
      {state.status === "loading" ? (
        <Loading text="Đang xác thực email…" />
      ) : state.status === "error" ? (
        <Alert>{state.error}</Alert>
      ) : (
        <Alert tone="success">Email {state.user.email} đã được xác thực.</Alert>
      )}
      {state.status !== "loading" && (
        <ButtonLink href={user ? "/dashboard" : "/login"} variant="primary" block>{user ? "Về trang tổng quan" : "Đăng nhập"}</ButtonLink>
      )}
    </AuthCard>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense>
      <Verify />
    </Suspense>
  );
}
