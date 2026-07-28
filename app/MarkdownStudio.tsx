"use client";

import {
  ChangeEvent,
  KeyboardEvent,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

const SAMPLE_MARKDOWN = `# 생각을 쓰면, 문서가 됩니다.

마크뷰는 **마크다운에만 집중**할 수 있는 가벼운 작업 공간입니다. 왼쪽에 쓰는 순간, 오른쪽에서 완성된 문서를 확인하세요.

> 좋은 문서는 화려한 도구보다, 생각을 방해하지 않는 조용한 공간에서 시작됩니다.

## 오늘 할 일

- [x] 마크뷰 열기
- [x] 첫 문장 적기
- [ ] 멋진 문서 완성하기

## 자주 쓰는 문법

| 문법 | 결과 |
| --- | --- |
| \`**굵게**\` | **굵게** |
| \`*기울임*\` | *기울임* |
| \`~~취소선~~\` | ~~취소선~~ |

\`\`\`javascript
const message = "Write beautifully.";
console.log(message);
\`\`\`

---

작업 내용은 이 브라우저에 자동으로 저장됩니다.`;

type ViewMode = "split" | "editor" | "preview";
type PreviewTheme = "paper" | "night";

/**
 * HTML에서 특별한 의미를 갖는 문자를 안전한 문자열로 바꿉니다.
 * 마크다운 원문을 화면에 출력하기 전에 사용해 스크립트 삽입을 막습니다.
 */
function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

/**
 * 링크 주소가 웹 문서에서 안전하게 사용할 수 있는 형식인지 확인합니다.
 * http, https, mailto, 문서 내부 링크와 상대 경로만 허용합니다.
 */
function sanitizeUrl(value: string): string {
  const decoded = value.trim().replaceAll("&amp;", "&");
  if (
    /^(https?:\/\/|mailto:|#|\/|\.\/|\.\.\/)/i.test(decoded) ||
    !/^[a-z][a-z0-9+.-]*:/i.test(decoded)
  ) {
    return escapeHtml(decoded);
  }
  return "#";
}

/**
 * 한 줄 안의 코드, 링크, 강조, 취소선 같은 인라인 문법을 HTML로 변환합니다.
 * 블록 단위 파싱 과정에서 일반 문장이나 제목을 꾸밀 때 사용합니다.
 */
function renderInline(source: string): string {
  const tokens: string[] = [];
  let output = escapeHtml(source);

  const hold = (html: string) => {
    const key = `\u0000${tokens.length}\u0000`;
    tokens.push(html);
    return key;
  };

  output = output.replace(/`([^`\n]+)`/g, (_, code: string) =>
    hold(`<code>${code}</code>`),
  );
  output = output.replace(
    /!\[([^\]]*)\]\((\S+?)(?:\s+&quot;([^"]*)&quot;)?\)/g,
    (_, alt: string, url: string, title?: string) =>
      hold(
        `<img src="${sanitizeUrl(url)}" alt="${alt}"${title ? ` title="${title}"` : ""} loading="lazy" />`,
      ),
  );
  output = output.replace(
    /\[([^\]]+)\]\((\S+?)(?:\s+&quot;([^"]*)&quot;)?\)/g,
    (_, label: string, url: string, title?: string) =>
      hold(
        `<a href="${sanitizeUrl(url)}"${title ? ` title="${title}"` : ""} target="_blank" rel="noreferrer">${label}</a>`,
      ),
  );
  output = output
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/__([^_]+)__/g, "<strong>$1</strong>")
    .replace(/~~([^~]+)~~/g, "<del>$1</del>")
    .replace(/(^|[^\w])\*([^*\n]+)\*/g, "$1<em>$2</em>")
    .replace(/(^|[^\w])_([^_\n]+)_/g, "$1<em>$2</em>");

  return output.replace(/\u0000(\d+)\u0000/g, (_, index: string) => {
    return tokens[Number(index)] ?? "";
  });
}

/**
 * 현재 줄이 마크다운 표의 구분선인지 판별합니다.
 * 헤더 다음 줄에 대시와 콜론으로 구성된 표 문법이 있는지 검사할 때 사용합니다.
 */
function isTableDivider(line: string): boolean {
  const cells = line.trim().replace(/^\||\|$/g, "").split("|");
  return (
    cells.length > 0 &&
    cells.every((cell) => /^:?-{3,}:?$/.test(cell.trim()))
  );
}

/**
 * 표 한 줄을 셀 배열로 나눕니다.
 * 줄 앞뒤의 선택적 파이프를 제거한 뒤 각 셀의 공백을 정리합니다.
 */
function splitTableRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((cell) => cell.trim());
}

/**
 * 마크다운 전체 문자열을 안전한 HTML 문서 조각으로 변환합니다.
 * 제목, 목록, 체크박스, 인용문, 표, 코드 블록 등 일반적인 문법을 지원합니다.
 */
function renderMarkdown(source: string): string {
  const lines = source.replace(/\r\n?/g, "\n").split("\n");
  const html: string[] = [];
  let index = 0;

  while (index < lines.length) {
    const line = lines[index];

    if (!line.trim()) {
      index += 1;
      continue;
    }

    const fence = line.match(/^```([\w-]*)\s*$/);
    if (fence) {
      const language = fence[1];
      const code: string[] = [];
      index += 1;
      while (index < lines.length && !/^```\s*$/.test(lines[index])) {
        code.push(lines[index]);
        index += 1;
      }
      index += 1;
      html.push(
        `<pre><span class="code-language">${escapeHtml(language || "text")}</span><code>${escapeHtml(code.join("\n"))}</code></pre>`,
      );
      continue;
    }

    const heading = line.match(/^(#{1,6})\s+(.+)$/);
    if (heading) {
      const level = heading[1].length;
      html.push(`<h${level}>${renderInline(heading[2])}</h${level}>`);
      index += 1;
      continue;
    }

    if (/^\s*(---+|\*\*\*+|___+)\s*$/.test(line)) {
      html.push("<hr />");
      index += 1;
      continue;
    }

    if (
      line.includes("|") &&
      index + 1 < lines.length &&
      isTableDivider(lines[index + 1])
    ) {
      const headers = splitTableRow(line);
      const alignments = splitTableRow(lines[index + 1]).map((cell) => {
        if (cell.startsWith(":") && cell.endsWith(":")) return "center";
        if (cell.endsWith(":")) return "right";
        return "left";
      });
      index += 2;
      const rows: string[][] = [];
      while (index < lines.length && lines[index].includes("|")) {
        rows.push(splitTableRow(lines[index]));
        index += 1;
      }
      html.push(
        `<div class="table-wrap"><table><thead><tr>${headers
          .map(
            (cell, cellIndex) =>
              `<th style="text-align:${alignments[cellIndex] ?? "left"}">${renderInline(cell)}</th>`,
          )
          .join("")}</tr></thead><tbody>${rows
          .map(
            (row) =>
              `<tr>${row
                .map(
                  (cell, cellIndex) =>
                    `<td style="text-align:${alignments[cellIndex] ?? "left"}">${renderInline(cell)}</td>`,
                )
                .join("")}</tr>`,
          )
          .join("")}</tbody></table></div>`,
      );
      continue;
    }

    if (/^\s*>\s?/.test(line)) {
      const quote: string[] = [];
      while (index < lines.length && /^\s*>\s?/.test(lines[index])) {
        quote.push(lines[index].replace(/^\s*>\s?/, ""));
        index += 1;
      }
      html.push(`<blockquote>${quote.map(renderInline).join("<br />")}</blockquote>`);
      continue;
    }

    const unordered = line.match(/^\s*[-+*]\s+(.+)$/);
    const ordered = line.match(/^\s*\d+[.)]\s+(.+)$/);
    if (unordered || ordered) {
      const tag = unordered ? "ul" : "ol";
      const items: string[] = [];
      const itemPattern = unordered
        ? /^\s*[-+*]\s+(.+)$/
        : /^\s*\d+[.)]\s+(.+)$/;

      while (index < lines.length) {
        const item = lines[index].match(itemPattern);
        if (!item) break;
        const task = item[1].match(/^\[([ xX])\]\s+(.+)$/);
        if (task) {
          const checked = task[1].toLowerCase() === "x";
          items.push(
            `<li class="task-item"><span class="task-check${checked ? " checked" : ""}" aria-hidden="true">${checked ? "✓" : ""}</span><span>${renderInline(task[2])}</span></li>`,
          );
        } else {
          items.push(`<li>${renderInline(item[1])}</li>`);
        }
        index += 1;
      }
      html.push(`<${tag}>${items.join("")}</${tag}>`);
      continue;
    }

    const paragraph: string[] = [line.trim()];
    index += 1;
    while (
      index < lines.length &&
      lines[index].trim() &&
      !/^(#{1,6})\s+/.test(lines[index]) &&
      !/^```/.test(lines[index]) &&
      !/^\s*(>|[-+*]\s+|\d+[.)]\s+)/.test(lines[index]) &&
      !/^\s*(---+|\*\*\*+|___+)\s*$/.test(lines[index])
    ) {
      if (
        lines[index].includes("|") &&
        index + 1 < lines.length &&
        isTableDivider(lines[index + 1])
      ) {
        break;
      }
      paragraph.push(lines[index].trim());
      index += 1;
    }
    html.push(`<p>${paragraph.map(renderInline).join("<br />")}</p>`);
  }

  return html.join("\n");
}

/**
 * 숫자를 한국어 환경에 맞는 천 단위 표기로 바꿉니다.
 * 글자 수와 단어 수를 상태 표시줄에 보여줄 때 사용합니다.
 */
function formatNumber(value: number): string {
  return new Intl.NumberFormat("ko-KR").format(value);
}

/**
 * 입력한 문서 제목을 다운로드에 안전한 파일 이름으로 정리합니다.
 * 제목이 비어 있으면 기본 이름인 새-문서를 반환합니다.
 */
function normalizeFileName(title: string): string {
  return (
    title
      .trim()
      .replace(/[\\/:*?"<>|]/g, "")
      .replace(/\s+/g, "-")
      .slice(0, 60) || "새-문서"
  );
}

/**
 * 마크다운 작성, 실시간 미리보기, 파일 입출력을 제공하는 메인 화면입니다.
 * 사용자는 별도 가입 없이 문서를 작성하고 브라우저에 자동 저장할 수 있습니다.
 */
export default function MarkdownStudio() {
  const [markdown, setMarkdown] = useState(SAMPLE_MARKDOWN);
  const [documentTitle, setDocumentTitle] = useState("나의 첫 마크다운");
  const [viewMode, setViewMode] = useState<ViewMode>("split");
  const [previewTheme, setPreviewTheme] = useState<PreviewTheme>("paper");
  const [savedLabel, setSavedLabel] = useState("자동 저장됨");
  const [toast, setToast] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);
  const editorRef = useRef<HTMLTextAreaElement>(null);

  const renderedHtml = useMemo(() => renderMarkdown(markdown), [markdown]);
  const characterCount = markdown.length;
  const wordCount = markdown.trim() ? markdown.trim().split(/\s+/).length : 0;
  const readingMinutes = Math.max(1, Math.ceil(wordCount / 250));

  // 이전 작업을 불러오고 사용자의 화면 테마 설정을 복원합니다.
  useEffect(() => {
    const storedMarkdown = window.localStorage.getItem("markview:markdown");
    const storedTitle = window.localStorage.getItem("markview:title");
    const storedTheme = window.localStorage.getItem(
      "markview:theme",
    ) as PreviewTheme | null;
    const frame = window.requestAnimationFrame(() => {
      if (storedMarkdown) setMarkdown(storedMarkdown);
      if (storedTitle) setDocumentTitle(storedTitle);
      if (storedTheme === "paper" || storedTheme === "night") {
        setPreviewTheme(storedTheme);
      }
    });
    return () => window.cancelAnimationFrame(frame);
  }, []);

  // 문서가 바뀔 때마다 잠시 기다렸다가 브라우저 저장소에 자동 저장합니다.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      window.localStorage.setItem("markview:markdown", markdown);
      window.localStorage.setItem("markview:title", documentTitle);
      window.localStorage.setItem("markview:theme", previewTheme);
      setSavedLabel("자동 저장됨");
    }, 450);
    return () => window.clearTimeout(timer);
  }, [documentTitle, markdown, previewTheme]);

  /**
   * 편집기에 입력된 마크다운을 반영하고 저장 대기 상태를 표시합니다.
   * 사용자가 본문을 수정할 때 textarea의 변경 이벤트와 함께 호출됩니다.
   */
  function handleMarkdownChange(event: ChangeEvent<HTMLTextAreaElement>) {
    setMarkdown(event.target.value);
    setSavedLabel("저장 중…");
  }

  /**
   * 상단 문서 제목을 변경하고 저장 대기 상태를 표시합니다.
   * 내보내는 파일 이름에도 정리된 문서 제목이 사용됩니다.
   */
  function handleTitleChange(event: ChangeEvent<HTMLInputElement>) {
    setDocumentTitle(event.target.value);
    setSavedLabel("저장 중…");
  }

  /**
   * 미리보기를 종이색과 야간색 사이에서 전환합니다.
   * 선택한 테마는 다른 문서 내용과 함께 브라우저에 자동 저장됩니다.
   */
  function togglePreviewTheme() {
    setPreviewTheme((theme) => (theme === "paper" ? "night" : "paper"));
    setSavedLabel("저장 중…");
  }

  // 안내 메시지는 표시 후 자동으로 사라지게 합니다.
  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(""), 2200);
    return () => window.clearTimeout(timer);
  }, [toast]);

  /**
   * 사용자가 선택한 마크다운 파일을 편집기에 불러옵니다.
   * 파일 이름은 문서 제목으로 사용하며 내용은 즉시 미리보기에 반영됩니다.
   */
  async function handleFileOpen(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    const content = await file.text();
    setMarkdown(content);
    setDocumentTitle(file.name.replace(/\.(md|markdown|txt)$/i, ""));
    setToast("문서를 불러왔어요");
    event.target.value = "";
  }

  /**
   * 현재 편집 중인 내용을 .md 파일로 내려받습니다.
   * 상단의 내보내기 버튼이나 Command/Ctrl+S 단축키로 실행할 수 있습니다.
   */
  function downloadMarkdown() {
    const blob = new Blob([markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${normalizeFileName(documentTitle)}.md`;
    link.click();
    URL.revokeObjectURL(url);
    setToast("마크다운 파일을 저장했어요");
  }

  /**
   * 변환된 HTML을 클립보드에 복사합니다.
   * 블로그나 이메일 등 HTML을 받는 다른 편집기에 붙여넣을 때 사용합니다.
   */
  async function copyHtml() {
    await navigator.clipboard.writeText(renderedHtml);
    setToast("HTML을 클립보드에 복사했어요");
  }

  /**
   * 편집기에서 Tab 키를 누르면 포커스 이동 대신 공백 두 칸을 삽입합니다.
   * Command/Ctrl+S를 누르면 브라우저 저장 창 대신 마크다운 파일을 내려받습니다.
   */
  function handleEditorKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "s") {
      event.preventDefault();
      downloadMarkdown();
      return;
    }

    if (event.key !== "Tab") return;
    event.preventDefault();
    const editor = event.currentTarget;
    const start = editor.selectionStart;
    const end = editor.selectionEnd;
    const nextValue = `${markdown.slice(0, start)}  ${markdown.slice(end)}`;
    setMarkdown(nextValue);
    window.requestAnimationFrame(() => {
      editor.selectionStart = editor.selectionEnd = start + 2;
    });
  }

  /**
   * 예제 문서를 다시 불러와 편집기를 초기 상태로 되돌립니다.
   * 사용자가 확인할 수 있도록 초기화 직후 짧은 안내 메시지도 표시합니다.
   */
  function restoreSample() {
    setMarkdown(SAMPLE_MARKDOWN);
    setDocumentTitle("나의 첫 마크다운");
    setToast("예제 문서를 다시 불러왔어요");
    editorRef.current?.focus();
  }

  return (
    <main className={`studio-shell theme-${previewTheme}`}>
      <header className="topbar">
        <a className="brand" href="#" aria-label="마크뷰 홈">
          <span className="brand-mark" aria-hidden="true">
            M<span>↘</span>
          </span>
          <span className="brand-name">마크뷰</span>
          <span className="beta-pill">BETA</span>
        </a>

        <div className="document-identity">
          <span className="document-dot" aria-hidden="true" />
          <input
            className="title-input"
            value={documentTitle}
            onChange={handleTitleChange}
            aria-label="문서 제목"
            maxLength={60}
          />
          <span className="save-state">
            <span aria-hidden="true">✓</span> {savedLabel}
          </span>
        </div>

        <nav className="top-actions" aria-label="문서 작업">
          <button
            className="icon-button"
            type="button"
            onClick={togglePreviewTheme}
            aria-label={
              previewTheme === "paper" ? "어두운 테마 사용" : "밝은 테마 사용"
            }
            title="미리보기 테마"
          >
            {previewTheme === "paper" ? "◐" : "☀"}
          </button>
          <button
            className="secondary-button"
            type="button"
            onClick={() => fileInputRef.current?.click()}
          >
            <span aria-hidden="true">↥</span> 불러오기
          </button>
          <button
            className="primary-button"
            type="button"
            onClick={downloadMarkdown}
          >
            <span aria-hidden="true">↓</span> 내보내기
          </button>
          <input
            ref={fileInputRef}
            className="sr-only"
            type="file"
            accept=".md,.markdown,.txt,text/markdown,text/plain"
            onChange={handleFileOpen}
          />
        </nav>
      </header>

      <section className="mobile-view-switch" aria-label="보기 방식">
        <button
          type="button"
          className={viewMode === "editor" ? "active" : ""}
          onClick={() => setViewMode("editor")}
        >
          편집
        </button>
        <button
          type="button"
          className={viewMode === "split" ? "active" : ""}
          onClick={() => setViewMode("split")}
        >
          나란히
        </button>
        <button
          type="button"
          className={viewMode === "preview" ? "active" : ""}
          onClick={() => setViewMode("preview")}
        >
          미리보기
        </button>
      </section>

      <section className={`workspace mode-${viewMode}`}>
        <section className="editor-pane" aria-label="마크다운 편집기">
          <div className="pane-heading">
            <div>
              <span className="eyebrow">MARKDOWN</span>
              <h1>작성</h1>
            </div>
            <button className="text-button" type="button" onClick={restoreSample}>
              예제 복원
            </button>
          </div>

          <div className="editor-wrap">
            <textarea
              ref={editorRef}
              value={markdown}
              onChange={handleMarkdownChange}
              onKeyDown={handleEditorKeyDown}
              aria-label="마크다운 내용"
              spellCheck={false}
            />
          </div>

          <footer className="pane-footer editor-footer">
            <span>
              <i className="status-light" aria-hidden="true" />
              Markdown
            </span>
            <span>{formatNumber(characterCount)}자</span>
            <span>{formatNumber(wordCount)}단어</span>
          </footer>
        </section>

        <section className="preview-pane" aria-label="마크다운 미리보기">
          <div className="pane-heading preview-heading">
            <div>
              <span className="eyebrow">PREVIEW</span>
              <h2>미리보기</h2>
            </div>
            <div className="preview-actions">
              <span className="live-indicator">
                <i aria-hidden="true" />
                실시간
              </span>
              <button className="text-button" type="button" onClick={copyHtml}>
                HTML 복사
              </button>
            </div>
          </div>

          <article
            className="markdown-preview"
            dangerouslySetInnerHTML={{ __html: renderedHtml }}
          />

          <footer className="pane-footer preview-footer">
            <span>읽는 시간 약 {readingMinutes}분</span>
            <span>마지막 변경이 바로 반영됩니다</span>
          </footer>
        </section>
      </section>

      <div
        className={`toast ${toast ? "visible" : ""}`}
        role="status"
        aria-live="polite"
      >
        <span aria-hidden="true">✓</span>
        {toast}
      </div>
    </main>
  );
}
