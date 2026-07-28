import assert from "node:assert/strict";
import test from "node:test";

/**
 * 완성된 워커를 불러와 마크뷰 첫 화면의 HTML 응답을 반환합니다.
 * 빌드 결과가 실제 배포 환경에서도 렌더링되는지 확인할 때 사용합니다.
 */
async function render() {
  const workerUrl = new URL("../dist/server/index.js", import.meta.url);
  workerUrl.searchParams.set("test", `${process.pid}-${Date.now()}`);
  const { default: worker } = await import(workerUrl.href);

  return worker.fetch(
    new Request("http://localhost/", {
      headers: { accept: "text/html" },
    }),
    {
      ASSETS: {
        fetch: async () => new Response("Not found", { status: 404 }),
      },
    },
    {
      waitUntil() {},
      passThroughOnException() {},
    },
  );
}

test("마크뷰 작업 화면을 서버에서 렌더링한다", async () => {
  const response = await render();
  assert.equal(response.status, 200);
  assert.match(response.headers.get("content-type") ?? "", /^text\/html\b/i);

  const html = await response.text();
  assert.match(html, /<title>마크뷰/);
  assert.match(html, /마크다운 편집기/);
  assert.match(html, /미리보기/);
  assert.match(html, /내보내기/);
  assert.doesNotMatch(html, /codex-preview|Your site is taking shape/i);
});
