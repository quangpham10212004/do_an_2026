"use client";

/*
 * Phiên bản ảnh đại diện dùng chung toàn app: tăng khi người dùng đổi / gỡ ảnh để mọi <Avatar userId> tải lại ngay
 * (URL đổi ?v=), kể cả ở tab khác (qua sự kiện storage).
 */
const KEY = "mmp.avatarVersion";
const listeners = new Set<() => void>();
let version = "0";

function read(): string {
  try { return window.localStorage.getItem(KEY) ?? "0"; } catch { return version; }
}

if (typeof window !== "undefined") {
  version = read();
  window.addEventListener("storage", (e) => {
    if (e.key === KEY) { version = e.newValue ?? "0"; listeners.forEach((l) => l()); }
  });
}

export const avatarVersion = {
  subscribe(cb: () => void) { listeners.add(cb); return () => { listeners.delete(cb); }; },
  get: () => version,
  getServer: () => "0",
  bump() {
    version = String(Date.now());
    try { window.localStorage.setItem(KEY, version); } catch { /* bỏ qua: chế độ riêng tư */ }
    listeners.forEach((l) => l());
  },
};
