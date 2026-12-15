import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const { clientIp } = createRequire(import.meta.url)("../client-ip.js");

test("không có proxy tin cậy: bỏ X-Forwarded-For do client tự đặt", () => {
  assert.equal(clientIp("1.2.3.4", "10.0.0.9", 0), "10.0.0.9");
});

test("có N proxy tin cậy: lấy phần tử do proxy ngoài cùng ghi", () => {
  assert.equal(clientIp("9.9.9.9, 1.2.3.4", "10.0.0.9", 1), "1.2.3.4");
  assert.equal(clientIp("1.2.3.4, 10.0.0.2", "10.0.0.9", 2), "1.2.3.4");
  assert.equal(clientIp(undefined, "10.0.0.9", 1), "10.0.0.9");
});
