"use client";

import type { ReactNode } from "react";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth";
import TimeZoneScope from "@/components/TimeZoneScope";
import AppShell from "./AppShell";
import PublicShell from "./PublicShell";

/** Chọn khung theo trạng thái đăng nhập: chưa đăng nhập → trang công khai; đã đăng nhập → sidebar + thanh trên. */
export default function Chrome({ children }: { children: ReactNode }) {
  const { ready, user } = useAuth();
  const pathname = usePathname();
  if (!ready) return <div className="min-h-screen bg-bg" />;
  if (pathname === "/") return children;
  // /register giữ nguyên khung công khai cả sau khi có user: đổi khung sẽ remount trang và mất màn "Kiểm tra email".
  if (!user || pathname === "/register") {
    // Mentor và blog được thiết kế cho khung có thanh bên; với khách thì tự căn lề như vùng nội dung của khung đó.
    const browsing = pathname.startsWith("/mentors") || pathname.startsWith("/blog");
    return <PublicShell>{browsing ? <div className="app-main">{children}</div> : children}</PublicShell>;
  }
  return (
    <AppShell user={user}>
      <TimeZoneScope>{children}</TimeZoneScope>
    </AppShell>
  );
}
