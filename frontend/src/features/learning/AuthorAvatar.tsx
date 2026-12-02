"use client";

import { Avatar } from "@/components/ui";

/** Ảnh đại diện tác giả blog / người bình luận; chưa có ảnh thì lùi về chữ cái đầu. */
export default function AuthorAvatar({ userId, name, size = "md" }: { userId: string; name: string; size?: "sm" | "md" | "lg" | "xl" }) {
  return <Avatar name={name} userId={userId} size={size} />;
}

/** Trang cá nhân của tác giả: mentor -> /mentors/{id}, còn lại -> /mentees/{id}. */
export function authorHref(userId: string, role?: string | null): string {
  return role === "MENTOR" ? `/mentors/${userId}` : `/mentees/${userId}`;
}
