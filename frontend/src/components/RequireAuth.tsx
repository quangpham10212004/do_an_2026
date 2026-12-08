"use client";

import { useEffect, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import type { Role, SessionUser } from "@/types";
import { Alert, Loading } from "./ui";

/** Bảo vệ trang: yêu cầu đăng nhập và (tuỳ chọn) đúng vai trò. */
interface RequireAuthProps {
  roles?: Role[];
  loginHref?: string;
  /** Nội dung trang, hoặc hàm nhận người dùng đã đăng nhập (chắc chắn khác null). */
  children: ReactNode | ((user: SessionUser) => ReactNode);
}

export default function RequireAuth({ roles, loginHref = "/login", children }: RequireAuthProps) {
  const { ready, user } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (ready && !user) router.replace(loginHref);
  }, [ready, user, router, loginHref]);

  if (!ready || !user) return <Loading />;
  if (roles && !roles.includes(user.role)) {
    return <Alert tone="warning" title="Không có quyền truy cập">Trang này không dành cho vai trò của bạn.</Alert>;
  }
  return typeof children === "function" ? children(user) : children;
}
