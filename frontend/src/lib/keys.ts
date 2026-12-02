import type { KeyboardEvent } from "react";

/** Enter gửi, Shift+Enter xuống dòng; bỏ qua khi đang gõ bằng bộ gõ (IME, ví dụ Telex/VNI) để không gửi nhầm. */
export function isSubmitKey(e: KeyboardEvent<HTMLElement>): boolean {
  return e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing && e.keyCode !== 229;
}
