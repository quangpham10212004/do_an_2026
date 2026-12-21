"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Menu, X } from "lucide-react";
import { api } from "@/lib/api";
import type { NotificationList, SessionUser } from "@/types";
import { Button } from "@/components/ui";
import VerifyEmailBanner from "@/components/VerifyEmailBanner";
import { ACCOUNT_LINKS, NAV, activeItem } from "./nav";
import { mentoringApi } from "@/features/mentoring/api";
import { paymentApi } from "@/features/payment/api";
import { verifyAdminApi } from "@/features/verification/api";
import { AccountMenu, NotificationBell } from "./HeaderMenus";
import BrandMark from "./BrandMark";

function Brand({ href, className }: { href: string; className: string }) {
  return (
    <Link href={href} className={className}>
      <span className="brand-mark"><BrandMark width={28} height={24} /></span>
      MentorHub
    </Link>
  );
}

/** Đếm thông báo + tin nhắn chưa đọc, làm mới mỗi 30 giây, khi đổi trang và khi gọi refresh(). */
function useUnread(user: SessionUser, pathname: string) {
  const [notifications, setNotifications] = useState(0);
  const [messages, setMessages] = useState(0);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let active = true;
    const load = () => {
      api<NotificationList>("/api/mentoring/notifications?limit=1")
        .then((res) => active && setNotifications(res.unreadCount))
        .catch(() => {});
      // US-33 (PRD-MSG-2) — số tin nhắn chưa đọc.
      if (user.role !== "ADMIN") {
        api<{ unread: number }>("/api/mentoring/conversations/unread-count")
          .then((res) => active && setMessages(res.unread))
          .catch(() => {});
      }
    };
    load();
    const timer = setInterval(load, 30000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [user, pathname, tick]);
  return { notifications, messages, refresh: useCallback(() => setTick((n) => n + 1), []) };
}

/**
 * Huy hiệu đếm trên sidebar admin: xác thực chờ (GET /api/admin/verification/queue -> counts.PENDING),
 * tranh chấp đang mở, yêu cầu rút tiền, báo cáo tin nhắn mở. Lỗi một nguồn thì bỏ huy hiệu đó.
 */
function useAdminCounts(enabled: boolean, pathname: string): Record<string, number> {
  const [c, setC] = useState<Record<string, number>>({});
  useEffect(() => {
    if (!enabled) return;
    let live = true;
    const set = (k: string, n: number) => live && setC((o) => ({ ...o, [k]: n }));
    verifyAdminApi.queue("UNCLEAR", "").then((r) => set("verification", r.counts?.UNCLEAR ?? r.stats.unclear)).catch(() => {});
    mentoringApi.adminDisputes("ACTIVE").then((r) => set("disputes", r.length)).catch(() => {});
    paymentApi.adminPayouts("REQUESTED").then((r) => set("payouts", r.length)).catch(() => {});
    mentoringApi.adminMessageReports("OPEN").then((r) => set("reports", r.length)).catch(() => {});
    return () => { live = false; };
  }, [enabled, pathname]);
  return c;
}

/** Khung có thanh bên (V3) cho mọi vai trò: nhóm điều hướng theo chủ đề + thanh trên nhỏ có chuông và menu tài khoản. */
function SideShell({ user, children }: { user: SessionUser; children: ReactNode }) {
  const pathname = usePathname();
  const [drawer, setDrawer] = useState(false);
  const drawerId = useId();
  const openDrawerRef = useRef<HTMLButtonElement>(null);
  const closeDrawerRef = useRef<HTMLButtonElement>(null);
  const unread = useUnread(user, pathname);
  const current = activeItem(user.role, pathname);
  const counts = useAdminCounts(user.role === "ADMIN", pathname);
  const groups = user.role === "ADMIN" ? NAV.ADMIN : [...NAV[user.role], { label: "Tài khoản", items: ACCOUNT_LINKS[user.role] }].filter((g) => g.items.length);

  useEffect(() => setDrawer(false), [pathname]);

  const closeDrawer = useCallback(() => {
    setDrawer(false);
    openDrawerRef.current?.focus({ preventScroll: true });
  }, []);

  useEffect(() => {
    if (!drawer) return;
    closeDrawerRef.current?.focus({ preventScroll: true });
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      event.preventDefault();
      closeDrawer();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [drawer, closeDrawer]);

  return (
    <div className="shell">
      <div className="drawer-backdrop" data-open={drawer} onClick={closeDrawer} />
      <aside id={drawerId} className="sidebar" data-open={drawer} aria-label="Điều hướng chính">
        <div className="flex items-center justify-between pr-3">
          <Brand href={user.role === "ADMIN" ? "/admin" : "/dashboard"} className="sidebar-brand" />
          <Button ref={closeDrawerRef} variant="ghost" iconOnly icon={X} label="Đóng menu" className="topbar-menu" onClick={closeDrawer} />
        </div>
        <nav className="nav">
          {groups.map((group, i) => (
            <div key={group.label ?? i} className="nav-group">
              {group.label && <div className="nav-group-label">{group.label}</div>}
              {group.items.map((item) => {
                const Icon = item.icon;
                return (
                  <Link key={item.href} href={item.href} className="nav-item" aria-current={current?.href === item.href ? "page" : undefined}>
                    <Icon aria-hidden="true" />
                    {item.label}
                    {item.badge === "messages" && unread.messages > 0 && (
                      <span className="count" aria-label={`${unread.messages} tin nhắn chưa đọc`}>{unread.messages > 99 ? "99+" : unread.messages}</span>
                    )}
                    {item.badge && item.badge !== "messages" && (counts[item.badge] ?? 0) > 0 && (
                      <span className="count" aria-label={`${counts[item.badge]} mục chờ xử lý`}>{counts[item.badge]}</span>
                    )}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
        <div className="sidebar-foot text-small text-ink-subtle">Đồ án tốt nghiệp · E22CNPM03</div>
      </aside>
      <div className="flex min-w-0 flex-col">
        <header className="topbar">
          <Button ref={openDrawerRef} variant="ghost" iconOnly icon={Menu} label="Mở menu" className="topbar-menu"
            aria-controls={drawerId} aria-expanded={drawer} onClick={() => setDrawer(true)} />
          <div className="topbar-title">{current?.label ?? ""}</div>
          <NotificationBell unread={unread.notifications} onChanged={unread.refresh} />
          <AccountMenu user={user} />
        </header>
        <VerifyEmailBanner />
        <main className="page">{children}</main>
      </div>
    </div>
  );
}

export default function AppShell({ user, children }: { user: SessionUser; children: ReactNode }) {
  return <SideShell user={user}>{children}</SideShell>;
}
