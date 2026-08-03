#!/usr/bin/env python3
"""마크뷰 Windows 데스크톱 앱.

Windows용 Python과 Tk를 사용해 인터넷 연결 없이 마크다운 문서를
작성하고 미리 볼 수 있는 독립 실행형 편집기를 제공합니다.
"""

from __future__ import annotations

import json
import os
import re
import sys
import webbrowser
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from tkinter import (
    BOTH,
    BOTTOM,
    END,
    HORIZONTAL,
    LEFT,
    RIGHT,
    TOP,
    VERTICAL,
    WORD,
    Button,
    Entry,
    Event,
    Frame,
    Label,
    Menu,
    PanedWindow,
    PhotoImage,
    Scrollbar,
    StringVar,
    Text,
    Tk,
    Toplevel,
    filedialog,
    font,
    messagebox,
)
from typing import List, Optional, Sequence, Tuple


APP_NAME = "마크뷰"
APP_VERSION = "2.2.11"

COLORS = {
    "top": "#112829",
    "editor": "#172f30",
    "editor_alt": "#1b3839",
    "editor_text": "#ccdad6",
    "paper": "#f7f6f0",
    "paper_alt": "#eeeee7",
    "ink": "#183132",
    "muted": "#6f7975",
    "line": "#d8d8d0",
    "coral": "#ff6947",
    "coral_hover": "#ff7a5c",
    "mint": "#27ad85",
    "night": "#0f2425",
    "night_alt": "#193334",
    "night_text": "#b9c9c5",
}

SAMPLE_MARKDOWN = """# 생각을 쓰면, 문서가 됩니다.

마크뷰는 **마크다운에만 집중**할 수 있는 조용한 데스크톱 앱입니다.
왼쪽에 쓰는 순간, 오른쪽에서 완성된 문서를 확인하세요.

> 좋은 문서는 생각을 방해하지 않는 공간에서 시작됩니다.

## 오늘 할 일

- [x] 마크뷰 열기
- [x] 첫 문장 적기
- [ ] 멋진 문서 완성하기

## 자주 쓰는 문법

| 문법 | 결과 |
| --- | --- |
| `**굵게**` | **굵게** |
| `*기울임*` | *기울임* |
| `~~취소선~~` | ~~취소선~~ |

```python
message = "Write beautifully."
print(message)
```

---

문서는 자동으로 임시 저장됩니다. Ctrl+S로 파일에 저장할 수 있습니다.
"""

INLINE_PATTERN = re.compile(
    r"(`[^`\n]+`|\*\*[^*\n]+\*\*|~~[^~\n]+~~|"
    r"\[[^\]\n]+\]\([^\s)\n]+\)|\*[^*\n]+\*|_[^_\n]+_)"
)


@dataclass
class Block:
    """렌더링할 마크다운 블록 한 개를 표현합니다."""

    kind: str
    text: str
    level: int = 0
    meta: str = ""


def is_table_divider(line: str) -> bool:
    """표 헤더 아래의 대시 구분선인지 확인합니다.

    파이프로 나눈 모든 셀이 세 개 이상의 대시와 선택적 콜론으로
    구성되어 있으면 마크다운 표 구분선으로 판단합니다.
    """

    cells = line.strip().strip("|").split("|")
    return bool(cells) and all(
        re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in cells
    )


def split_table_row(line: str) -> List[str]:
    """마크다운 표 한 줄을 공백이 정리된 셀 목록으로 바꿉니다.

    줄 앞뒤의 선택적 파이프를 제거한 다음 각 셀의 내용을 반환합니다.
    """

    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def parse_blocks(markdown: str) -> List[Block]:
    """마크다운 원문을 미리보기용 블록 목록으로 분석합니다.

    제목, 문단, 인용문, 목록, 체크박스, 표, 코드 블록과 구분선을
    인식하며 결과는 Tk 텍스트 위젯에서 순서대로 렌더링할 수 있습니다.
    """

    lines = markdown.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: List[Block] = []
    index = 0

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()

        if not stripped:
            index += 1
            continue

        fence_match = re.fullmatch(r"```([\w-]*)\s*", stripped)
        if fence_match:
            language = fence_match.group(1) or "text"
            code_lines: List[str] = []
            index += 1
            while index < len(lines) and not re.fullmatch(
                r"```\s*", lines[index].strip()
            ):
                code_lines.append(lines[index])
                index += 1
            if index < len(lines):
                index += 1
            blocks.append(Block("code", "\n".join(code_lines), meta=language))
            continue

        heading_match = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if heading_match:
            blocks.append(
                Block(
                    "heading",
                    heading_match.group(2),
                    level=len(heading_match.group(1)),
                )
            )
            index += 1
            continue

        if re.fullmatch(r"(?:-{3,}|\*{3,}|_{3,})", stripped):
            blocks.append(Block("rule", ""))
            index += 1
            continue

        if (
            "|" in line
            and index + 1 < len(lines)
            and is_table_divider(lines[index + 1])
        ):
            table_lines = [split_table_row(line)]
            index += 2
            while index < len(lines) and "|" in lines[index]:
                table_lines.append(split_table_row(lines[index]))
                index += 1
            column_widths = [
                max(
                    len(row[column]) if column < len(row) else 0
                    for row in table_lines
                )
                for column in range(max(len(row) for row in table_lines))
            ]
            formatted_rows = []
            for row_index, row in enumerate(table_lines):
                padded = [
                    (row[column] if column < len(row) else "").ljust(width)
                    for column, width in enumerate(column_widths)
                ]
                formatted_rows.append("  │  ".join(padded))
                if row_index == 0:
                    formatted_rows.append("──┼──".join("─" * width for width in column_widths))
            blocks.append(Block("table", "\n".join(formatted_rows)))
            continue

        if re.match(r"^\s*>\s?", line):
            quote_lines: List[str] = []
            while index < len(lines) and re.match(r"^\s*>\s?", lines[index]):
                quote_lines.append(re.sub(r"^\s*>\s?", "", lines[index]))
                index += 1
            blocks.append(Block("quote", "\n".join(quote_lines)))
            continue

        list_match = re.match(r"^\s*([-+*]|\d+[.)])\s+(.+)$", line)
        if list_match:
            ordered = list_match.group(1)[0].isdigit()
            number = 1
            while index < len(lines):
                item_match = re.match(r"^\s*([-+*]|\d+[.)])\s+(.+)$", lines[index])
                if not item_match:
                    break
                item_text = item_match.group(2)
                task_match = re.match(r"^\[([ xX])\]\s+(.+)$", item_text)
                if task_match:
                    checked = task_match.group(1).lower() == "x"
                    blocks.append(
                        Block(
                            "task",
                            task_match.group(2),
                            meta="checked" if checked else "unchecked",
                        )
                    )
                else:
                    prefix = f"{number}." if ordered else "•"
                    blocks.append(Block("list", item_text, meta=prefix))
                    number += 1
                index += 1
            continue

        paragraph_lines = [stripped]
        index += 1
        while index < len(lines):
            next_line = lines[index]
            next_stripped = next_line.strip()
            if not next_stripped:
                break
            if (
                re.match(r"^(#{1,6})\s+", next_stripped)
                or re.match(r"^```", next_stripped)
                or re.match(r"^\s*(>|[-+*]\s+|\d+[.)]\s+)", next_line)
                or re.fullmatch(r"(?:-{3,}|\*{3,}|_{3,})", next_stripped)
            ):
                break
            if (
                "|" in next_line
                and index + 1 < len(lines)
                and is_table_divider(lines[index + 1])
            ):
                break
            paragraph_lines.append(next_stripped)
            index += 1
        blocks.append(Block("paragraph", "\n".join(paragraph_lines)))

    return blocks


def safe_link(url: str) -> Optional[str]:
    """미리보기에서 열 수 있는 안전한 외부 링크만 반환합니다.

    http, https, mailto 주소만 허용하며 그 외 스킴은 열지 않습니다.
    """

    if re.match(r"^(https?://|mailto:)", url, re.IGNORECASE):
        return url
    return None


def document_stats(markdown: str) -> Tuple[int, int, int]:
    """문서의 글자 수, 단어 수와 예상 읽기 시간을 계산합니다.

    상태 표시줄에 간단한 문서 통계를 표시할 때 사용합니다.
    """

    characters = len(markdown)
    words = len(markdown.split()) if markdown.strip() else 0
    reading_minutes = max(1, (words + 249) // 250)
    return characters, words, reading_minutes


def resource_path(relative_path: str) -> Path:
    """개발 실행과 PyInstaller 실행에서 공통으로 리소스 경로를 찾습니다.

    단일 실행 파일에서는 PyInstaller 임시 폴더를, 소스 실행에서는
    Windows 앱 소스 폴더를 기준으로 아이콘 같은 리소스를 반환합니다.
    """

    bundle_root = getattr(sys, "_MEIPASS", None)
    base = Path(bundle_root) if bundle_root else Path(__file__).resolve().parent
    return base / relative_path


def enable_windows_dpi_awareness() -> None:
    """고해상도 Windows 화면에서 Tk 인터페이스가 흐려지지 않게 설정합니다.

    최신 API를 먼저 사용하고 지원되지 않는 Windows에서는 이전 API로
    대체하며, 다른 운영체제에서 자체 검사를 실행할 때는 아무것도 하지 않습니다.
    """

    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


class MarkviewApp:
    """마크다운 편집과 미리보기를 제공하는 데스크톱 앱입니다."""

    def __init__(self, root: Tk) -> None:
        """앱 상태와 화면 구성요소를 초기화합니다.

        Tk 루트 창을 전달하면 메뉴, 도구 모음, 편집기와 미리보기를 만들고
        이전 자동 저장 내용을 복원합니다.
        """

        self.root = root
        self.current_file: Optional[Path] = None
        self.dirty = False
        self.preview_theme = "paper"
        self.preview_only = False
        self.preview_scroll_fraction = 0.0
        self.scroll_sync_enabled = True
        self.scroll_sync_active = False
        self.render_job: Optional[str] = None
        self.autosave_job: Optional[str] = None
        self.link_counter = 0
        self.find_window: Optional[Toplevel] = None
        self.find_preview_mode = False
        self.find_var = StringVar()
        self.replace_var = StringVar()
        self.find_status_var = StringVar(value="")
        self.editor_wrap = True
        self.content_zoom = 0
        appdata = Path(
            os.environ.get(
                "APPDATA",
                str(Path.home() / "AppData" / "Roaming"),
            )
        )
        self.autosave_path = appdata / "Markview" / "session.json"
        self.title_var = StringVar(value="나의 첫 마크다운")
        self.save_state_var = StringVar(value="자동 저장됨")
        self.stats_var = StringVar(value="0자  ·  0단어")
        self.reading_var = StringVar(value="읽는 시간 약 1분")

        self.root.title(f"{APP_NAME} — 마크다운 편집기")
        self.root.geometry("1240x800")
        self.root.minsize(900, 620)
        self.root.configure(background=COLORS["top"])
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self._configure_window_icon()
        self._configure_fonts()
        self._build_menu()
        self._build_toolbar()
        self._build_workspace()
        self._bind_shortcuts()
        self.title_var.trace("w", self._on_title_change)
        self.find_var.trace_add("write", self._on_find_query_change)
        self._restore_session()
        self._schedule_render()

    def _configure_window_icon(self) -> None:
        """창과 작업 표시줄에 Windows용 마크뷰 아이콘을 적용합니다.

        PNG는 Tk 창과 상단 브랜드 영역에 사용하고 ICO는 Windows 기본
        창 아이콘으로 함께 적용하며, 일부 형식을 읽지 못해도 실행합니다.
        """

        self.window_icon_image = None
        logo_path = resource_path("assets/Markview.png")
        if logo_path.exists():
            try:
                self.window_icon_image = PhotoImage(file=str(logo_path))
                self.root.iconphoto(True, self.window_icon_image)
            except Exception:
                self.window_icon_image = None

        icon_path = resource_path("assets/Markview.ico")
        if not icon_path.exists():
            return
        try:
            self.root.iconbitmap(default=str(icon_path))
        except Exception:
            pass

    def _configure_fonts(self) -> None:
        """앱에서 사용할 시스템 글꼴 묶음을 준비합니다.

        Windows 기본 한글 글꼴과 고정폭 글꼴을 우선 사용하고 없는 경우
        Tk가 적절한 시스템 글꼴로 대체합니다.
        """

        self.font_ui = font.Font(family="Malgun Gothic", size=11)
        self.font_ui_small = font.Font(family="Malgun Gothic", size=9)
        self.font_ui_bold = font.Font(
            family="Malgun Gothic", size=11, weight="bold"
        )
        self.font_title = font.Font(
            family="Malgun Gothic", size=25, weight="bold"
        )
        self.font_h2 = font.Font(
            family="Malgun Gothic", size=18, weight="bold"
        )
        self.font_h3 = font.Font(
            family="Malgun Gothic", size=14, weight="bold"
        )
        self.font_bold = font.Font(
            family="Malgun Gothic", size=12, weight="bold"
        )
        self.font_italic = font.Font(
            family="Malgun Gothic", size=12, slant="italic"
        )
        self.font_strike = font.Font(
            family="Malgun Gothic", size=12, overstrike=True
        )
        self.font_body = font.Font(family="Malgun Gothic", size=12)
        self.font_mono = font.Font(family="Consolas", size=11)
        self.font_code = font.Font(family="Consolas", size=10)

    def _build_menu(self) -> None:
        """Windows 메뉴 막대에 파일과 보기 명령을 추가합니다.

        새 문서, 열기, 저장, 테마 전환과 앱 종료를 메뉴에서도 실행할 수
        있도록 표준 단축키와 함께 구성합니다.
        """

        menubar = Menu(self.root)
        file_menu = Menu(menubar, tearoff=False)
        file_menu.add_command(
            label="새 문서",
            command=self.new_document,
            accelerator="Ctrl+N",
        )
        file_menu.add_command(
            label="열기…",
            command=self.open_document,
            accelerator="Ctrl+O",
        )
        file_menu.add_separator()
        file_menu.add_command(
            label="저장",
            command=self.save_document,
            accelerator="Ctrl+S",
        )
        file_menu.add_command(
            label="다른 이름으로 저장…",
            command=self.save_document_as,
            accelerator="Ctrl+Shift+S",
        )
        file_menu.add_separator()
        file_menu.add_command(label="종료", command=self.close, accelerator="Alt+F4")
        menubar.add_cascade(label="파일", menu=file_menu)

        edit_menu = Menu(menubar, tearoff=False)
        edit_menu.add_command(
            label="찾기 및 바꾸기…",
            command=self.show_find,
            accelerator="Ctrl+F",
        )
        edit_menu.add_command(
            label="다음 찾기",
            command=self.find_next,
            accelerator="F3",
        )
        edit_menu.add_command(
            label="이전 찾기",
            command=self.find_previous,
            accelerator="Shift+F3",
        )
        menubar.add_cascade(label="편집", menu=edit_menu)

        view_menu = Menu(menubar, tearoff=False)
        view_menu.add_command(
            label="미리보기 테마 전환",
            command=self.toggle_preview_theme,
            accelerator="Ctrl+D",
        )
        view_menu.add_command(
            label="미리보기 전용 전환",
            command=self.toggle_preview_only,
            accelerator="Ctrl+2",
        )
        view_menu.add_command(
            label="스크롤 동기화 전환",
            command=self.toggle_scroll_sync,
        )
        view_menu.add_command(
            label="편집기에 포커스",
            command=self.focus_editor,
            accelerator="Ctrl+1",
        )
        view_menu.add_separator()
        view_menu.add_command(
            label="편집기 줄바꿈 전환",
            command=self.toggle_editor_wrap,
            accelerator="Ctrl+Alt+W",
        )
        view_menu.add_command(
            label="글자 크게",
            command=lambda: self.adjust_content_zoom(1),
            accelerator="Ctrl++",
        )
        view_menu.add_command(
            label="글자 작게",
            command=lambda: self.adjust_content_zoom(-1),
            accelerator="Ctrl+-",
        )
        view_menu.add_command(
            label="글자 크기 초기화",
            command=self.reset_content_zoom,
            accelerator="Ctrl+0",
        )
        menubar.add_cascade(label="보기", menu=view_menu)
        self.root.configure(menu=menubar)

    def _make_button(
        self,
        parent: Frame,
        text: str,
        command,
        primary: bool = False,
        width: Optional[int] = None,
    ) -> Button:
        """상단 도구 모음에 맞는 공통 버튼을 생성합니다.

        부모 프레임, 표시 문구와 실행 함수를 전달하고 강조 버튼이 필요한
        경우 primary를 참으로 설정합니다.
        """

        background = COLORS["coral"] if primary else COLORS["top"]
        active = COLORS["coral_hover"] if primary else COLORS["editor_alt"]
        return Button(
            parent,
            text=text,
            command=command,
            width=width,
            padx=13,
            pady=7,
            background=background,
            foreground="#ffffff",
            activebackground=active,
            activeforeground="#ffffff",
            highlightbackground=background,
            highlightthickness=0,
            borderwidth=0,
            relief="flat",
            font=self.font_ui_bold,
            cursor="hand2",
        )

    def _build_toolbar(self) -> None:
        """브랜드, 문서 제목과 파일 작업 버튼이 있는 상단 바를 만듭니다.

        문서 저장 상태와 현재 파일 작업을 한눈에 확인하고 실행할 수 있도록
        창의 상단에 고정합니다.
        """

        toolbar = Frame(self.root, background=COLORS["top"], height=76)
        toolbar.pack(side=TOP, fill="x")
        toolbar.pack_propagate(False)

        brand_area = Frame(toolbar, background=COLORS["top"])
        brand_area.pack(side=LEFT, padx=(22, 14), fill="y")
        if self.window_icon_image is not None:
            Label(
                brand_area,
                image=self.window_icon_image,
                background=COLORS["top"],
                borderwidth=0,
            ).pack(side=LEFT, pady=14)
        else:
            Label(
                brand_area,
                text="M",
                width=3,
                background=COLORS["coral"],
                foreground="#ffffff",
                font=font.Font(
                    family="Helvetica",
                    size=16,
                    weight="bold",
                ),
            ).pack(side=LEFT, pady=20)
        Label(
            brand_area,
            text="마크뷰",
            background=COLORS["top"],
            foreground="#ffffff",
            font=font.Font(
                family="Malgun Gothic", size=16, weight="bold"
            ),
        ).pack(side=LEFT, padx=(10, 0))

        actions = Frame(toolbar, background=COLORS["top"])
        actions.pack(side=RIGHT, padx=18)
        self._make_button(actions, "테마", self.toggle_preview_theme).pack(
            side=LEFT,
            padx=4,
        )
        self.preview_mode_button = self._make_button(
            actions,
            "미리보기만",
            self.toggle_preview_only,
        )
        self.preview_mode_button.pack(side=LEFT, padx=4)
        self.scroll_sync_button = self._make_button(
            actions,
            "동기화 켬",
            self.toggle_scroll_sync,
        )
        self.scroll_sync_button.pack(side=LEFT, padx=4)
        self._make_button(actions, "새 문서", self.new_document).pack(
            side=LEFT, padx=4
        )
        self._make_button(actions, "열기", self.open_document).pack(
            side=LEFT, padx=4
        )
        self._make_button(
            actions, "저장", self.save_document, primary=True
        ).pack(side=LEFT, padx=4)

        title_area = Frame(toolbar, background=COLORS["top"])
        title_area.pack(expand=True, fill="both", padx=12)
        title_entry = Entry(
            title_area,
            textvariable=self.title_var,
            justify="center",
            background=COLORS["top"],
            foreground="#edf4f2",
            insertbackground=COLORS["coral"],
            highlightbackground=COLORS["top"],
            highlightcolor=COLORS["coral"],
            highlightthickness=1,
            borderwidth=0,
            relief="flat",
            font=self.font_ui_bold,
        )
        title_entry.pack(pady=(15, 2), ipadx=8, ipady=4)
        Label(
            title_area,
            textvariable=self.save_state_var,
            background=COLORS["top"],
            foreground="#8ca3a1",
            font=self.font_ui_small,
        ).pack()

    def _build_workspace(self) -> None:
        """좌우 분할 편집기와 미리보기 작업 공간을 만듭니다.

        사용자가 경계선을 드래그해 두 영역의 폭을 원하는 대로 조절할 수
        있도록 수평 PanedWindow를 사용합니다.
        """

        self.workspace = PanedWindow(
            self.root,
            orient=HORIZONTAL,
            sashwidth=5,
            sashrelief="flat",
            background=COLORS["coral"],
            borderwidth=0,
            relief="flat",
        )
        self.workspace.pack(fill=BOTH, expand=True)
        self._build_editor_pane()
        self._build_preview_pane()

    def _build_editor_pane(self) -> None:
        """마크다운을 입력하는 왼쪽 편집 영역을 구성합니다.

        고정폭 글꼴, 실행 취소, 세로·가로 스크롤과 문서 통계 표시를
        제공하며 입력 변경 이벤트를 실시간 렌더링에 연결합니다.
        """

        pane = Frame(self.workspace, background=COLORS["editor"])
        self.editor_pane = pane
        self.workspace.add(pane, minsize=340, stretch="always")

        header = Frame(pane, background=COLORS["editor"], height=64)
        header.pack(side=TOP, fill="x")
        header.pack_propagate(False)
        label_group = Frame(header, background=COLORS["editor"])
        label_group.pack(side=LEFT, padx=28, pady=11)
        Label(
            label_group,
            text="MARKDOWN",
            background=COLORS["editor"],
            foreground="#6f8e8a",
            font=font.Font(family="Menlo", size=8, weight="bold"),
        ).pack(anchor="w")
        Label(
            label_group,
            text="작성",
            background=COLORS["editor"],
            foreground="#f4f7f4",
            font=self.font_ui_bold,
        ).pack(anchor="w", pady=(3, 0))

        editor_frame = Frame(pane, background=COLORS["editor"])
        editor_frame.pack(fill=BOTH, expand=True)
        self.editor_scroll = Scrollbar(editor_frame, orient=VERTICAL)
        self.editor_xscroll = Scrollbar(editor_frame, orient=HORIZONTAL)
        self.editor = Text(
            editor_frame,
            wrap=WORD,
            undo=True,
            maxundo=-1,
            autoseparators=True,
            background=COLORS["editor"],
            foreground=COLORS["editor_text"],
            insertbackground=COLORS["coral"],
            selectbackground="#764d43",
            borderwidth=0,
            relief="flat",
            highlightthickness=0,
            padx=34,
            pady=28,
            font=self.font_mono,
            spacing1=2,
            spacing3=2,
            yscrollcommand=self._on_editor_scroll,
            xscrollcommand=self.editor_xscroll.set,
            tabs=("2c",),
        )
        self.editor_scroll.configure(command=self.editor.yview)
        self.editor_xscroll.configure(command=self.editor.xview)
        self.editor_scroll.pack(side=RIGHT, fill="y")
        self.editor.pack(side=LEFT, fill=BOTH, expand=True)
        self.editor.bind("<<Modified>>", self._on_editor_modified)
        self.editor.bind("<Tab>", self._insert_spaces)

        footer = Frame(pane, background=COLORS["editor_alt"], height=38)
        footer.pack(side=BOTTOM, fill="x")
        footer.pack_propagate(False)
        Label(
            footer,
            text="●  Markdown",
            background=COLORS["editor_alt"],
            foreground=COLORS["mint"],
            font=self.font_ui_small,
        ).pack(side=LEFT, padx=24)
        Label(
            footer,
            textvariable=self.stats_var,
            background=COLORS["editor_alt"],
            foreground="#678481",
            font=self.font_ui_small,
        ).pack(side=RIGHT, padx=24)

    def _build_preview_pane(self) -> None:
        """변환된 문서를 보여주는 오른쪽 미리보기 영역을 구성합니다.

        제목, 본문, 인용문, 코드, 표와 인라인 서식을 읽기 좋은 문서
        스타일로 표시하고 읽기 시간을 하단에 보여줍니다.
        """

        pane = Frame(self.workspace, background=COLORS["paper"])
        self.preview_pane = pane
        self.workspace.add(pane, minsize=340, stretch="always")

        self.preview_header = Frame(
            pane, background=COLORS["paper"], height=64
        )
        self.preview_header.pack(side=TOP, fill="x")
        self.preview_header.pack_propagate(False)
        label_group = Frame(self.preview_header, background=COLORS["paper"])
        self.preview_label_group = label_group
        label_group.pack(side=LEFT, padx=28, pady=11)
        self.preview_eyebrow = Label(
            label_group,
            text="PREVIEW",
            background=COLORS["paper"],
            foreground="#a09e93",
            font=font.Font(family="Menlo", size=8, weight="bold"),
        )
        self.preview_eyebrow.pack(anchor="w")
        self.preview_title = Label(
            label_group,
            text="미리보기",
            background=COLORS["paper"],
            foreground=COLORS["ink"],
            font=self.font_ui_bold,
        )
        self.preview_title.pack(anchor="w", pady=(3, 0))
        self.live_label = Label(
            self.preview_header,
            text="●  실시간",
            background=COLORS["paper"],
            foreground=COLORS["mint"],
            font=self.font_ui_small,
        )
        self.live_label.pack(side=RIGHT, padx=28)

        preview_frame = Frame(pane, background=COLORS["paper"])
        self.preview_frame = preview_frame
        preview_frame.pack(fill=BOTH, expand=True)
        self.preview_scroll = Scrollbar(preview_frame, orient=VERTICAL)
        self.preview = Text(
            preview_frame,
            wrap=WORD,
            state="disabled",
            background=COLORS["paper"],
            foreground=COLORS["ink"],
            borderwidth=0,
            relief="flat",
            highlightthickness=0,
            padx=58,
            pady=45,
            font=self.font_body,
            spacing1=2,
            spacing3=8,
            cursor="arrow",
            yscrollcommand=self._on_preview_scroll,
        )
        self.preview_scroll.configure(command=self.preview.yview)
        self.preview_scroll.pack(side=RIGHT, fill="y")
        self.preview.pack(side=LEFT, fill=BOTH, expand=True)

        self.preview_footer = Frame(
            pane, background=COLORS["paper_alt"], height=38
        )
        self.preview_footer.pack(side=BOTTOM, fill="x")
        self.preview_footer.pack_propagate(False)
        self.reading_label = Label(
            self.preview_footer,
            textvariable=self.reading_var,
            background=COLORS["paper_alt"],
            foreground="#8e8d85",
            font=self.font_ui_small,
        )
        self.reading_label.pack(side=LEFT, padx=24)
        self.instant_label = Label(
            self.preview_footer,
            text="마지막 변경이 바로 반영됩니다",
            background=COLORS["paper_alt"],
            foreground="#8e8d85",
            font=self.font_ui_small,
        )
        self.instant_label.pack(side=RIGHT, padx=24)
        self._configure_preview_tags()

    def _configure_preview_tags(self) -> None:
        """현재 미리보기 테마에 맞춰 텍스트 서식 태그를 설정합니다.

        종이색과 야간색 테마 전환 시 제목, 본문, 코드와 인용문 색상을
        한 번에 갱신합니다.
        """

        night = self.preview_theme == "night"
        body = COLORS["night_text"] if night else "#293d3d"
        heading = "#edf4f1" if night else COLORS["ink"]
        muted = "#8da4a1" if night else "#526763"
        code_bg = COLORS["night_alt"] if night else "#132c2d"
        inline_bg = "#274142" if night else "#ebeae3"

        self.preview.tag_configure(
            "body", font=self.font_body, foreground=body, spacing3=10
        )
        self.preview.tag_configure(
            "h1",
            font=self.font_title,
            foreground=heading,
            spacing1=8,
            spacing3=22,
        )
        self.preview.tag_configure(
            "h2",
            font=self.font_h2,
            foreground=heading,
            spacing1=20,
            spacing3=13,
        )
        self.preview.tag_configure(
            "h3",
            font=self.font_h3,
            foreground=heading,
            spacing1=14,
            spacing3=10,
        )
        self.preview.tag_configure("strong", font=self.font_bold, foreground=heading)
        self.preview.tag_configure("em", font=self.font_italic, foreground=muted)
        self.preview.tag_configure("strike", font=self.font_strike, foreground=muted)
        self.preview.tag_configure(
            "inline_code",
            font=self.font_code,
            foreground=COLORS["coral"],
            background=inline_bg,
        )
        self.preview.tag_configure(
            "quote",
            font=self.font_italic,
            foreground=muted,
            background=COLORS["night_alt"] if night else COLORS["paper_alt"],
            lmargin1=20,
            lmargin2=20,
            rmargin=20,
            spacing1=10,
            spacing3=10,
        )
        self.preview.tag_configure(
            "code",
            font=self.font_code,
            foreground="#d9e6e2",
            background=code_bg,
            lmargin1=18,
            lmargin2=18,
            rmargin=18,
            spacing1=12,
            spacing3=12,
        )
        self.preview.tag_configure(
            "code_label",
            font=self.font_ui_small,
            foreground="#77908d",
            background=code_bg,
            lmargin1=18,
            lmargin2=18,
            rmargin=18,
            spacing1=8,
        )
        self.preview.tag_configure(
            "list", font=self.font_body, foreground=body, lmargin1=14, lmargin2=34
        )
        self.preview.tag_configure(
            "task_done",
            font=self.font_body,
            foreground=body,
            lmargin1=14,
            lmargin2=38,
        )
        self.preview.tag_configure(
            "task_open",
            font=self.font_body,
            foreground=body,
            lmargin1=14,
            lmargin2=38,
        )
        self.preview.tag_configure(
            "table",
            font=self.font_code,
            foreground=body,
            background=COLORS["night_alt"] if night else COLORS["paper_alt"],
            lmargin1=14,
            lmargin2=14,
            rmargin=14,
            spacing1=8,
            spacing3=8,
        )
        self.preview.tag_configure(
            "rule", font=self.font_body, foreground=COLORS["line"], justify="center"
        )
        self.preview.tag_configure(
            "preview_find_all",
            background="#826f2a" if night else "#ffe784",
            foreground="#ffffff" if night else COLORS["ink"],
        )
        self.preview.tag_configure(
            "preview_find_current",
            background=COLORS["coral"],
            foreground="#ffffff",
        )

    def _on_editor_scroll(self, first: str, last: str) -> None:
        """편집기 스크롤바를 갱신하고 미리보기를 같은 진행률로 이동합니다.

        동기화가 켜진 분할 화면에서만 반대쪽을 움직이며 프로그램이 만든
        스크롤 알림은 다시 전달하지 않아 양방향 반복을 방지합니다.
        """

        self.editor_scroll.set(first, last)
        if (
            not self.scroll_sync_enabled
            or self.preview_only
            or self.scroll_sync_active
        ):
            return
        self.scroll_sync_active = True
        try:
            fraction = float(first)
            self.preview_scroll_fraction = fraction
            self.preview.yview_moveto(fraction)
        finally:
            self.scroll_sync_active = False

    def _on_preview_scroll(self, first: str, last: str) -> None:
        """미리보기 스크롤바를 갱신하고 편집기를 같은 진행률로 이동합니다.

        사용자가 오른쪽 미리보기를 움직여도 왼쪽 편집기가 따라오며,
        미리보기 전용 모드에서는 독립적인 읽기 위치만 기록합니다.
        """

        self.preview_scroll.set(first, last)
        self.preview_scroll_fraction = float(first)
        if (
            not self.scroll_sync_enabled
            or self.preview_only
            or self.scroll_sync_active
        ):
            return
        self.scroll_sync_active = True
        try:
            self.editor.yview_moveto(float(first))
        finally:
            self.scroll_sync_active = False

    def _bind_shortcuts(self) -> None:
        """편집 작업에 필요한 키보드 단축키를 창 전체에 연결합니다.

        Windows Control 키를 기준으로 새 문서, 열기, 저장, 테마 전환과
        편집기 포커스를 빠르게 실행할 수 있습니다.
        """

        self.root.bind_all("<Control-n>", self._shortcut_new)
        self.root.bind_all("<Control-o>", self._shortcut_open)
        self.root.bind_all("<Control-s>", self._shortcut_save)
        self.root.bind_all("<Control-Shift-S>", self._shortcut_save_as)
        self.root.bind_all("<Control-f>", self._shortcut_find)
        self.root.bind_all("<F3>", self._shortcut_find_next)
        self.root.bind_all("<Shift-F3>", self._shortcut_find_previous)
        self.root.bind_all("<Control-d>", self._shortcut_theme)
        self.root.bind_all("<Control-Key-2>", self._shortcut_preview_only)
        self.root.bind_all("<Control-Key-1>", self._shortcut_focus)
        self.root.bind_all("<Control-Alt-w>", self._shortcut_wrap)
        self.root.bind_all("<Control-plus>", self._shortcut_zoom_in)
        self.root.bind_all("<Control-equal>", self._shortcut_zoom_in)
        self.root.bind_all("<Control-minus>", self._shortcut_zoom_out)
        self.root.bind_all("<Control-Key-0>", self._shortcut_zoom_reset)
        self.root.bind_all("<Control-MouseWheel>", self._shortcut_mouse_zoom)

    def _shortcut_new(self, _event: Event) -> str:
        """Ctrl+N 입력을 새 문서 명령으로 전달합니다."""

        self.new_document()
        return "break"

    def _shortcut_open(self, _event: Event) -> str:
        """Ctrl+O 입력을 파일 열기 명령으로 전달합니다."""

        self.open_document()
        return "break"

    def _shortcut_save(self, _event: Event) -> str:
        """Ctrl+S 입력을 현재 문서 저장 명령으로 전달합니다."""

        self.save_document()
        return "break"

    def _shortcut_save_as(self, _event: Event) -> str:
        """Ctrl+Shift+S 입력을 다른 이름 저장 명령으로 전달합니다."""

        self.save_document_as()
        return "break"

    def _shortcut_find(self, _event: Event) -> str:
        """Ctrl+F 입력으로 현재 화면에 맞는 찾기 창을 표시합니다."""

        self.show_find()
        return "break"

    def _shortcut_find_next(self, _event: Event) -> str:
        """F3 입력으로 현재 검색어의 다음 위치를 선택합니다."""

        self.find_next()
        return "break"

    def _shortcut_find_previous(self, _event: Event) -> str:
        """Shift+F3 입력으로 현재 검색어의 이전 위치를 선택합니다."""

        self.find_previous()
        return "break"

    def _shortcut_theme(self, _event: Event) -> str:
        """Ctrl+D 입력을 미리보기 테마 전환으로 전달합니다."""

        self.toggle_preview_theme()
        return "break"

    def _shortcut_preview_only(self, _event: Event) -> str:
        """Ctrl+2 입력을 미리보기 전용 모드 전환으로 전달합니다."""

        self.toggle_preview_only()
        return "break"

    def _shortcut_focus(self, _event: Event) -> str:
        """Ctrl+1 입력을 편집 화면 복원과 포커스 명령으로 전달합니다."""

        self.focus_editor()
        return "break"

    def _shortcut_wrap(self, _event: Event) -> str:
        """Ctrl+Alt+W 입력으로 편집기 자동 줄바꿈을 전환합니다."""

        self.toggle_editor_wrap()
        return "break"

    def _shortcut_zoom_in(self, _event: Event) -> str:
        """Ctrl+더하기 입력으로 편집기와 미리보기 글자를 확대합니다."""

        self.adjust_content_zoom(1)
        return "break"

    def _shortcut_zoom_out(self, _event: Event) -> str:
        """Ctrl+빼기 입력으로 편집기와 미리보기 글자를 축소합니다."""

        self.adjust_content_zoom(-1)
        return "break"

    def _shortcut_zoom_reset(self, _event: Event) -> str:
        """Ctrl+0 입력으로 편집기와 미리보기 글자 크기를 초기화합니다."""

        self.reset_content_zoom()
        return "break"

    def _shortcut_mouse_zoom(self, event: Event) -> str:
        """Ctrl+마우스 휠 입력 방향에 따라 문서 글자 크기를 조절합니다."""

        self.adjust_content_zoom(1 if event.delta > 0 else -1)
        return "break"

    def _insert_spaces(self, _event: Event) -> str:
        """편집기에서 Tab 키를 공백 두 칸으로 입력합니다."""

        self.editor.insert("insert", "  ")
        return "break"

    def show_find(self) -> None:
        """현재 화면에 맞춰 편집기 또는 미리보기 찾기 창을 표시합니다.

        미리보기 전용 모드에서는 바꾸기 없이 렌더링된 문서를 검색하고,
        작성 화면에서는 기존 찾기 및 바꾸기 기능을 그대로 제공합니다.
        """

        preview_mode = self.preview_only
        if (
            self.find_window is not None
            and self.find_window.winfo_exists()
            and preview_mode != self.find_preview_mode
        ):
            self._close_find_replace()
        self.find_preview_mode = preview_mode
        self.show_find_replace()

    def show_find_replace(self) -> None:
        """편집기 위에 텍스트 찾기 및 바꾸기 도구 창을 표시합니다.

        이미 창이 열려 있으면 새 창을 만들지 않고 검색어 입력 칸으로
        포커스를 이동해 Ctrl+F를 반복해서 사용해도 상태를 유지합니다.
        """

        if self.find_window is not None and self.find_window.winfo_exists():
            self.find_window.deiconify()
            self.find_window.lift()
            self.find_window.focus_force()
            return

        window = Toplevel(self.root)
        self.find_window = window
        window.title(
            "미리보기 찾기" if self.find_preview_mode else "찾기 및 바꾸기"
        )
        window.resizable(False, False)
        window.transient(self.root)
        window.protocol("WM_DELETE_WINDOW", self._close_find_replace)
        window.bind("<Escape>", lambda _event: self._close_find_replace())

        body = Frame(window, padx=14, pady=14)
        body.pack(fill=BOTH, expand=True)
        Label(body, text="찾을 내용", anchor="w").grid(
            row=0, column=0, sticky="w", padx=(0, 10), pady=4
        )
        find_entry = Entry(body, textvariable=self.find_var, width=36)
        find_entry.grid(row=0, column=1, columnspan=3, sticky="ew", pady=4)
        button_row = 1 if self.find_preview_mode else 2
        if not self.find_preview_mode:
            Label(body, text="바꿀 내용", anchor="w").grid(
                row=1, column=0, sticky="w", padx=(0, 10), pady=4
            )
            Entry(body, textvariable=self.replace_var, width=36).grid(
                row=1, column=1, columnspan=3, sticky="ew", pady=4
            )
        Button(body, text="다음 찾기", command=self.find_next).grid(
            row=button_row, column=2, padx=3, pady=(10, 0)
        )
        Button(body, text="이전 찾기", command=self.find_previous).grid(
            row=button_row, column=1, padx=3, pady=(10, 0)
        )
        if not self.find_preview_mode:
            Button(body, text="바꾸기", command=self.replace_current).grid(
                row=button_row + 1, column=1, padx=3, pady=(7, 0)
            )
            Button(body, text="모두 바꾸기", command=self.replace_all).grid(
                row=button_row + 1, column=2, padx=3, pady=(7, 0)
            )
        Label(
            body,
            textvariable=self.find_status_var,
            anchor="e",
            foreground=COLORS["muted"],
        ).grid(
            row=button_row + (2 if not self.find_preview_mode else 1),
            column=1,
            columnspan=2,
            sticky="e",
            pady=(7, 0),
        )
        find_entry.bind("<Return>", lambda _event: self.find_next())
        find_entry.focus_set()

    def _close_find_replace(self) -> None:
        """찾기 및 바꾸기 도구 창을 닫고 참조를 초기화합니다."""

        if self.find_window is not None:
            self.find_window.destroy()
        self.find_window = None
        self.find_status_var.set("")
        self.preview.tag_remove("preview_find_all", "1.0", END)
        self.preview.tag_remove("preview_find_current", "1.0", END)
        if self.preview_only:
            self.preview.focus_set()
        else:
            self.editor.focus_set()

    def find_next(self) -> bool:
        """현재 검색어의 다음 위치를 찾아 선택하고 편집기 화면에 표시합니다.

        문서 끝까지 찾지 못하면 처음부터 한 번 더 검색하며, 검색어가
        없거나 일치하는 텍스트가 없으면 거짓을 반환합니다.
        """

        if self.find_window is None:
            self.find_preview_mode = self.preview_only
        needle = self.find_var.get()
        if not needle:
            return False
        if self.find_preview_mode:
            return self._find_next_in_preview(needle)
        self._update_editor_find_status(needle)
        try:
            start = self.editor.index("sel.last")
        except Exception:
            start = self.editor.index("insert")
        position = self.editor.search(
            needle,
            start,
            stopindex=END,
            nocase=True,
        )
        if not position:
            position = self.editor.search(
                needle,
                "1.0",
                stopindex=start,
                nocase=True,
            )
        if not position:
            self.root.bell()
            return False
        end = f"{position}+{len(needle)}c"
        self.editor.tag_remove("sel", "1.0", END)
        self.editor.tag_add("sel", position, end)
        self.editor.mark_set("insert", end)
        self.editor.see(position)
        self.editor.focus_set()
        return True

    def find_previous(self) -> bool:
        """현재 검색어의 이전 위치를 찾아 선택하고 화면에 표시합니다.

        문서 처음 이전에는 마지막 결과로 순환하며 편집기와 미리보기
        검색 모드에서 동일한 Shift+F3 동작을 제공합니다.
        """

        if self.find_window is None:
            self.find_preview_mode = self.preview_only
        needle = self.find_var.get()
        if not needle:
            return False
        if self.find_preview_mode:
            return self._find_previous_in_preview(needle)
        self._update_editor_find_status(needle)
        try:
            start = self.editor.index("sel.first")
        except Exception:
            start = self.editor.index("insert")
        position = self.editor.search(
            needle,
            start,
            stopindex="1.0",
            backwards=True,
            nocase=True,
        )
        if not position:
            position = self.editor.search(
                needle,
                END,
                stopindex=start,
                backwards=True,
                nocase=True,
            )
        if not position:
            self.root.bell()
            return False
        end = f"{position}+{len(needle)}c"
        self.editor.tag_remove("sel", "1.0", END)
        self.editor.tag_add("sel", position, end)
        self.editor.mark_set("insert", position)
        self.editor.see(position)
        self.editor.focus_set()
        return True

    def _update_editor_find_status(self, needle: str) -> None:
        """편집기 전체의 검색 결과 개수를 찾아 검색창에 표시합니다.

        대소문자를 구분하지 않은 단순 문자열 개수를 사용해 다음·이전
        이동 전에 사용자가 전체 결과 규모를 바로 알 수 있게 합니다.
        """

        document = self.editor.get("1.0", "end-1c")
        count = document.casefold().count(needle.casefold()) if needle else 0
        self.find_status_var.set(
            f"{count:,}개 결과" if count else ("결과 없음" if needle else "")
        )

    def _highlight_preview_matches(self, needle: str) -> int:
        """미리보기에서 검색어와 일치하는 모든 문구를 강조합니다.

        대소문자를 구분하지 않고 문서 전체를 한 번 순회하며 일치 개수를
        반환하고, 다음 찾기에서 사용할 공통 강조 태그를 적용합니다.
        """

        self.preview.tag_remove("preview_find_all", "1.0", END)
        if not needle:
            return 0
        count = 0
        position = "1.0"
        while True:
            position = self.preview.search(
                needle,
                position,
                stopindex=END,
                nocase=True,
            )
            if not position:
                break
            end = f"{position}+{len(needle)}c"
            self.preview.tag_add("preview_find_all", position, end)
            position = end
            count += 1
        self.find_status_var.set(f"{count:,}개 결과")
        return count

    def _find_next_in_preview(self, needle: str) -> bool:
        """미리보기 검색의 다음 결과를 강조하고 화면 안으로 이동합니다.

        마지막 결과 다음에는 문서 처음으로 순환하며 편집 내용은 변경하지
        않고 렌더링된 미리보기의 태그와 스크롤 위치만 갱신합니다.
        """

        if self._highlight_preview_matches(needle) == 0:
            self.preview.tag_remove("preview_find_current", "1.0", END)
            self.root.bell()
            return False
        current_ranges = self.preview.tag_ranges("preview_find_current")
        start = current_ranges[1] if current_ranges else "1.0"
        position = self.preview.search(
            needle,
            start,
            stopindex=END,
            nocase=True,
        )
        if not position:
            position = self.preview.search(
                needle,
                "1.0",
                stopindex=END,
                nocase=True,
            )
        if not position:
            return False
        end = f"{position}+{len(needle)}c"
        self.preview.tag_remove("preview_find_current", "1.0", END)
        self.preview.tag_add("preview_find_current", position, end)
        self.preview.tag_raise("preview_find_current")
        self.preview.see(position)
        return True

    def _find_previous_in_preview(self, needle: str) -> bool:
        """미리보기 검색의 이전 결과를 강조하고 화면 안으로 이동합니다.

        첫 결과 이전에는 문서 마지막으로 순환하며 모든 일치 강조는
        유지하고 현재 결과만 코랄색 태그로 구분합니다.
        """

        if self._highlight_preview_matches(needle) == 0:
            self.preview.tag_remove("preview_find_current", "1.0", END)
            self.root.bell()
            return False
        current_ranges = self.preview.tag_ranges("preview_find_current")
        start = current_ranges[0] if current_ranges else END
        position = self.preview.search(
            needle,
            start,
            stopindex="1.0",
            backwards=True,
            nocase=True,
        )
        if not position:
            position = self.preview.search(
                needle,
                END,
                stopindex="1.0",
                backwards=True,
                nocase=True,
            )
        if not position:
            return False
        end = f"{position}+{len(needle)}c"
        self.preview.tag_remove("preview_find_current", "1.0", END)
        self.preview.tag_add("preview_find_current", position, end)
        self.preview.tag_raise("preview_find_current")
        self.preview.see(position)
        return True

    def _on_find_query_change(self, *_args) -> None:
        """미리보기 검색어가 바뀌면 일치 강조와 결과 개수를 즉시 갱신합니다.

        편집기 찾기 및 바꾸기 모드에서는 입력 포커스를 방해하지 않도록
        자동 선택하지 않고 사용자가 Enter나 F3을 눌렀을 때 이동합니다.
        """

        if self.find_window is None or not self.find_window.winfo_exists():
            return
        if not self.find_preview_mode:
            self._update_editor_find_status(self.find_var.get())
            return
        self.preview.tag_remove("preview_find_current", "1.0", END)
        count = self._highlight_preview_matches(self.find_var.get())
        if count == 0:
            self.find_status_var.set("결과 없음" if self.find_var.get() else "")

    def replace_current(self) -> None:
        """현재 선택 영역이 검색어와 같으면 바꾼 뒤 다음 결과를 찾습니다."""

        needle = self.find_var.get()
        if not needle:
            return
        try:
            selected = self.editor.get("sel.first", "sel.last")
        except Exception:
            selected = ""
        if selected != needle:
            self.find_next()
            return
        self.editor.delete("sel.first", "sel.last")
        self.editor.insert("insert", self.replace_var.get())
        self.find_next()

    def replace_all(self) -> None:
        """문서 전체에서 검색어를 바꾸고 변경된 개수를 안내합니다."""

        needle = self.find_var.get()
        if not needle:
            return
        markdown = self.editor.get("1.0", "end-1c")
        count = markdown.count(needle)
        if count == 0:
            self.root.bell()
            return
        self.editor.delete("1.0", END)
        self.editor.insert("1.0", markdown.replace(needle, self.replace_var.get()))
        messagebox.showinfo(
            "모두 바꾸기",
            f"{count:,}개 항목을 바꿨습니다.",
            parent=self.find_window or self.root,
        )

    def _on_title_change(self, *_args) -> None:
        """문서 제목 변경을 감지해 저장 대기 상태로 표시합니다."""

        self.dirty = True
        self.save_state_var.set("저장 중…")
        self._update_window_title()
        self._schedule_autosave()

    def _update_window_title(self) -> None:
        """현재 문서명과 저장되지 않은 변경 상태를 창 제목에 반영합니다.

        변경 내용이 있으면 문서명 앞에 별표를 표시해 창을 전환한
        상태에서도 저장 필요 여부를 쉽게 확인할 수 있게 합니다.
        """

        marker = "* " if self.dirty else ""
        title = self.title_var.get().strip() or "제목 없는 문서"
        self.root.title(f"{marker}{title} — {APP_NAME}")

    def _on_editor_modified(self, _event: Event) -> None:
        """본문 변경을 감지해 렌더링과 자동 저장을 예약합니다."""

        if not self.editor.edit_modified():
            return
        self.editor.edit_modified(False)
        self.dirty = True
        self.save_state_var.set("저장 중…")
        self._update_window_title()
        self._schedule_render()
        self._schedule_autosave()

    def _schedule_render(self) -> None:
        """연속 입력이 끝난 뒤 미리보기를 갱신하도록 예약합니다.

        빠르게 타이핑할 때 매 키 입력마다 무거운 작업을 반복하지 않도록
        기존 예약을 취소하고 120밀리초 뒤에 한 번 렌더링합니다.
        """

        if self.render_job is not None:
            self.root.after_cancel(self.render_job)
        self.render_job = self.root.after(120, self.render_preview)

    def _schedule_autosave(self) -> None:
        """마지막 변경 뒤 자동 저장 세션 기록을 예약합니다."""

        if self.autosave_job is not None:
            self.root.after_cancel(self.autosave_job)
        self.autosave_job = self.root.after(650, self._write_session)

    def _insert_inline(
        self, text: str, base_tags: Sequence[str] = ("body",)
    ) -> None:
        """문장 안의 강조, 코드와 링크를 서식 태그와 함께 삽입합니다.

        블록 태그 목록을 전달하면 제목이나 목록 안에서도 인라인 문법을
        그대로 조합해 표시할 수 있습니다.
        """

        cursor = 0
        for match in INLINE_PATTERN.finditer(text):
            if match.start() > cursor:
                self.preview.insert(END, text[cursor : match.start()], tuple(base_tags))
            token = match.group(0)
            tags = list(base_tags)
            display = token

            if token.startswith("`"):
                display = token[1:-1]
                tags.append("inline_code")
            elif token.startswith("**"):
                display = token[2:-2]
                tags.append("strong")
            elif token.startswith("~~"):
                display = token[2:-2]
                tags.append("strike")
            elif token.startswith("["):
                link_match = re.fullmatch(r"\[([^\]]+)\]\(([^)]+)\)", token)
                if link_match:
                    display = link_match.group(1)
                    url = safe_link(link_match.group(2))
                    if url:
                        self.link_counter += 1
                        link_tag = f"link_{self.link_counter}"
                        self.preview.tag_configure(
                            link_tag,
                            foreground=COLORS["coral"],
                            underline=True,
                        )
                        self.preview.tag_bind(
                            link_tag,
                            "<Button-1>",
                            partial(self._open_link_event, url),
                        )
                        self.preview.tag_bind(
                            link_tag,
                            "<Enter>",
                            self._show_link_cursor,
                        )
                        self.preview.tag_bind(
                            link_tag,
                            "<Leave>",
                            self._hide_link_cursor,
                        )
                        tags.append(link_tag)
            elif token.startswith("*") or token.startswith("_"):
                display = token[1:-1]
                tags.append("em")

            self.preview.insert(END, display, tuple(tags))
            cursor = match.end()

        if cursor < len(text):
            self.preview.insert(END, text[cursor:], tuple(base_tags))

    def _open_link_event(self, url: str, _event: Event) -> None:
        """미리보기 링크를 사용자의 기본 브라우저에서 엽니다."""

        webbrowser.open(url)

    def _show_link_cursor(self, _event: Event) -> None:
        """링크 위에 포인터가 있을 때 클릭 가능한 커서를 표시합니다."""

        self.preview.configure(cursor="hand2")

    def _hide_link_cursor(self, _event: Event) -> None:
        """링크에서 포인터가 벗어나면 기본 미리보기 커서로 되돌립니다."""

        self.preview.configure(cursor="arrow")

    def render_preview(self) -> None:
        """현재 편집기 내용을 분석해 오른쪽 문서 미리보기를 다시 그립니다.

        렌더링 후 글자·단어 수와 예상 읽기 시간도 함께 갱신합니다.
        """

        self.render_job = None
        self._capture_preview_scroll()
        self.scroll_sync_active = True
        markdown = self.editor.get("1.0", "end-1c")
        blocks = parse_blocks(markdown)
        self.link_counter = 0
        self.preview.configure(state="normal")
        self.preview.delete("1.0", END)

        for block in blocks:
            if block.kind == "heading":
                heading_tag = "h1" if block.level == 1 else "h2" if block.level == 2 else "h3"
                self._insert_inline(block.text, (heading_tag,))
                self.preview.insert(END, "\n", (heading_tag,))
            elif block.kind == "paragraph":
                self._insert_inline(block.text, ("body",))
                self.preview.insert(END, "\n\n", ("body",))
            elif block.kind == "quote":
                self._insert_inline(f"  {block.text}  ", ("quote",))
                self.preview.insert(END, "\n\n", ("quote",))
            elif block.kind == "code":
                self.preview.insert(END, f"  {block.meta.upper()}\n", ("code_label",))
                self.preview.insert(END, f"  {block.text}\n  ", ("code",))
                self.preview.insert(END, "\n\n", ("code",))
            elif block.kind == "list":
                self.preview.insert(END, f"{block.meta}  ", ("list",))
                self._insert_inline(block.text, ("list",))
                self.preview.insert(END, "\n", ("list",))
            elif block.kind == "task":
                marker = "✓" if block.meta == "checked" else "□"
                tag = "task_done" if block.meta == "checked" else "task_open"
                self.preview.insert(END, f"{marker}  ", (tag,))
                self._insert_inline(block.text, (tag,))
                self.preview.insert(END, "\n", (tag,))
            elif block.kind == "table":
                self.preview.insert(END, f"{block.text}\n", ("table",))
                self.preview.insert(END, "\n", ("body",))
            elif block.kind == "rule":
                self.preview.insert(END, "━━━━━━━━━━━━━━━━━━━━\n\n", ("rule",))

        self.preview.configure(state="disabled")
        if (
            self.find_preview_mode
            and self.find_window is not None
            and self.find_window.winfo_exists()
            and self.find_var.get()
        ):
            self._highlight_preview_matches(self.find_var.get())
        characters, words, reading_minutes = document_stats(markdown)
        self.stats_var.set(f"{characters:,}자  ·  {words:,}단어")
        self.reading_var.set(f"읽는 시간 약 {reading_minutes}분")
        self.root.after_idle(self._restore_preview_scroll)

    def _capture_preview_scroll(self) -> None:
        """현재 미리보기의 상대 스크롤 위치를 저장합니다.

        문서 재렌더링이나 화면 모드 전환 전에 호출하면 콘텐츠 높이가
        달라지더라도 읽던 지점에 가까운 위치를 다시 찾을 수 있습니다.
        """

        try:
            self.preview_scroll_fraction = self.preview.yview()[0]
        except (AttributeError, TclError):
            self.preview_scroll_fraction = 0.0

    def _restore_preview_scroll(self) -> None:
        """저장된 상대 위치로 미리보기 스크롤을 복원합니다.

        Tk가 변경된 레이아웃을 계산한 뒤 예약 호출해 분할 보기와
        미리보기 전용 보기 사이의 폭 및 줄바꿈 차이를 반영합니다.
        """

        fraction = min(max(self.preview_scroll_fraction, 0.0), 1.0)
        self.preview.update_idletasks()
        self.preview.yview_moveto(fraction)
        self.scroll_sync_active = False

    def _write_session(self) -> None:
        """현재 문서를 앱의 자동 저장 세션 파일에 기록합니다.

        원본 파일을 덮어쓰지 않고 복구용 세션만 저장하므로 저장하지 않은
        상태에서 앱을 종료해도 다음 실행 때 내용을 되살릴 수 있습니다.
        """

        self.autosave_job = None
        payload = {
            "title": self.title_var.get(),
            "markdown": self.editor.get("1.0", "end-1c"),
            "file": str(self.current_file) if self.current_file else None,
            "theme": self.preview_theme,
            "preview_only": self.preview_only,
            "scroll_sync": self.scroll_sync_enabled,
        }
        try:
            self.autosave_path.parent.mkdir(parents=True, exist_ok=True)
            self.autosave_path.write_text(
                json.dumps(payload, ensure_ascii=False),
                encoding="utf-8",
            )
            self.save_state_var.set("✓ 자동 저장됨")
        except OSError:
            self.save_state_var.set("자동 저장 실패")

    def _restore_session(self) -> None:
        """이전 실행에서 자동 저장한 문서와 화면 설정을 복원합니다."""

        markdown = SAMPLE_MARKDOWN
        try:
            if self.autosave_path.exists():
                payload = json.loads(self.autosave_path.read_text(encoding="utf-8"))
                markdown = payload.get("markdown") or SAMPLE_MARKDOWN
                self.title_var.set(payload.get("title") or "나의 첫 마크다운")
                stored_file = payload.get("file")
                self.current_file = Path(stored_file) if stored_file else None
                if payload.get("theme") == "night":
                    self.preview_theme = "night"
                    self._apply_preview_theme()
                if payload.get("preview_only") is True:
                    self.preview_only = True
                if payload.get("scroll_sync") is False:
                    self.scroll_sync_enabled = False
        except (OSError, ValueError, TypeError):
            markdown = SAMPLE_MARKDOWN

        self.editor.delete("1.0", END)
        self.editor.insert("1.0", markdown)
        self.editor.edit_modified(False)
        self.dirty = False
        self.save_state_var.set("✓ 자동 저장됨")
        self._update_window_title()
        self.scroll_sync_button.configure(
            text="동기화 켬" if self.scroll_sync_enabled else "동기화 끔"
        )
        self._apply_preview_mode()

    def _confirm_replace(self) -> bool:
        """저장되지 않은 변경을 저장, 버리기, 취소 중 선택하게 합니다.

        새 문서, 파일 열기와 앱 종료에서 공통으로 호출하며 저장을 선택한
        경우 실제 파일 기록이 성공해야 다음 동작을 계속 허용합니다.
        """

        if not self.dirty:
            return True
        choice = messagebox.askyesnocancel(
            "변경 내용 저장",
            "현재 문서의 변경 내용을 저장할까요?",
            parent=self.root,
        )
        if choice is None:
            return False
        if choice:
            return self.save_document()
        return True

    def new_document(self) -> None:
        """빈 마크다운 문서를 새로 시작합니다."""

        if not self._confirm_replace():
            return
        self.current_file = None
        self.title_var.set("제목 없는 문서")
        self.editor.delete("1.0", END)
        self.editor.edit_modified(False)
        self.dirty = False
        self.save_state_var.set("새 문서")
        self._update_window_title()
        self._schedule_render()
        self.focus_editor()

    def open_document(self) -> None:
        """파일 선택 창에서 마크다운 또는 텍스트 문서를 불러옵니다."""

        if not self._confirm_replace():
            return
        filename = filedialog.askopenfilename(
            parent=self.root,
            title="마크다운 문서 열기",
            filetypes=[
                ("마크다운 문서", "*.md *.markdown"),
                ("텍스트 문서", "*.txt"),
                ("모든 파일", "*.*"),
            ],
        )
        if not filename:
            return
        self._load_path(Path(filename))

    def open_documents(self, *filenames: str) -> None:
        """Windows 탐색기가 전달한 문서 파일을 현재 앱 창에서 엽니다.

        앱이 실행 중이거나 종료된 상태에서 마크다운 파일을 더블클릭하면
        설치 프로그램의 파일 연결을 통해 이 메서드로 경로가 전달됩니다.
        """

        document_paths = [
            Path(filename)
            for filename in filenames
            if filename and not filename.startswith("-psn_")
        ]
        if not document_paths:
            return
        if not self._confirm_replace():
            return
        self._load_path(document_paths[0])
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _load_path(self, path: Path) -> None:
        """지정한 UTF-8 문서를 읽어 편집기와 미리보기에 표시합니다."""

        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            messagebox.showerror(
                "문서를 열 수 없습니다",
                f"UTF-8 문서를 읽는 중 문제가 생겼습니다.\n{error}",
                parent=self.root,
            )
            return

        self.current_file = path
        self.title_var.set(path.stem)
        self.editor.delete("1.0", END)
        self.editor.insert("1.0", content)
        self.editor.edit_modified(False)
        self.dirty = False
        self.save_state_var.set("✓ 불러옴")
        self._update_window_title()
        self._schedule_render()
        self._schedule_autosave()

    def save_document(self) -> bool:
        """현재 문서를 연결된 파일에 저장합니다.

        아직 파일 경로가 정해지지 않은 새 문서는 다른 이름으로 저장 창을
        열며 저장 성공 여부를 참 또는 거짓으로 반환합니다.
        """

        if self.current_file is None:
            return self.save_document_as()
        return self._save_to_path(self.current_file)

    def save_document_as(self) -> bool:
        """현재 문서를 새 경로에 저장하고 성공 여부를 반환합니다."""

        suggested = re.sub(r'[\\/:*?"<>|]', "", self.title_var.get()).strip()
        filename = filedialog.asksaveasfilename(
            parent=self.root,
            title="마크다운 문서 저장",
            defaultextension=".md",
            initialfile=f"{suggested or '새-문서'}.md",
            filetypes=[
                ("마크다운 문서", "*.md"),
                ("텍스트 문서", "*.txt"),
            ],
        )
        if not filename:
            return False
        self.current_file = Path(filename)
        self.title_var.set(self.current_file.stem)
        return self._save_to_path(self.current_file)

    def _save_to_path(self, path: Path) -> bool:
        """현재 편집기 내용을 UTF-8 파일에 기록하고 성공 여부를 반환합니다."""

        try:
            path.write_text(self.editor.get("1.0", "end-1c"), encoding="utf-8")
        except OSError as error:
            messagebox.showerror(
                "문서를 저장할 수 없습니다",
                f"파일을 저장하는 중 문제가 생겼습니다.\n{error}",
                parent=self.root,
            )
            return False
        self.dirty = False
        self.save_state_var.set("✓ 파일에 저장됨")
        self._update_window_title()
        self._schedule_autosave()
        return True

    def toggle_preview_theme(self) -> None:
        """미리보기를 종이색과 야간색 테마 사이에서 전환합니다."""

        self.preview_theme = "night" if self.preview_theme == "paper" else "paper"
        self._apply_preview_theme()
        self._schedule_autosave()

    def toggle_preview_only(self) -> None:
        """작성 영역을 숨기거나 다시 표시해 미리보기 전용 모드를 전환합니다."""

        self.preview_only = not self.preview_only
        self._apply_preview_mode()
        self._schedule_autosave()

    def toggle_scroll_sync(self) -> None:
        """편집기와 미리보기의 양방향 스크롤 동기화를 전환합니다.

        기본값은 켜짐이며 다시 켤 때는 편집기의 현재 문서 진행률을
        미리보기에 즉시 적용하고 선택 상태를 자동 저장합니다.
        """

        self.scroll_sync_enabled = not self.scroll_sync_enabled
        self.scroll_sync_button.configure(
            text="동기화 켬" if self.scroll_sync_enabled else "동기화 끔"
        )
        if self.scroll_sync_enabled and not self.preview_only:
            self.preview_scroll_fraction = self.editor.yview()[0]
            self.root.after_idle(self._restore_preview_scroll)
        self._schedule_autosave()

    def _apply_preview_mode(self) -> None:
        """현재 미리보기 전용 상태를 작업 공간과 전환 버튼에 적용합니다.

        작성 영역을 복원할 때 편집기와 미리보기 순서를 다시 구성해
        Windows Tk의 PanedWindow에서도 항상 올바른 좌우 배치를 유지합니다.
        """

        self._capture_preview_scroll()
        pane_names = {str(name) for name in self.workspace.panes()}
        editor_name = str(self.editor_pane)
        preview_name = str(self.preview_pane)

        if self.preview_only:
            if editor_name in pane_names:
                self.workspace.forget(self.editor_pane)
            self.preview_mode_button.configure(text="작성 보기")
            self.root.after_idle(self._restore_preview_scroll)
            return

        if editor_name not in pane_names:
            if preview_name in pane_names:
                self.workspace.forget(self.preview_pane)
            self.workspace.add(
                self.editor_pane,
                minsize=340,
                stretch="always",
            )
            self.workspace.add(
                self.preview_pane,
                minsize=340,
                stretch="always",
            )
        self.preview_mode_button.configure(text="미리보기만")
        self.root.after_idle(self._restore_preview_scroll)

    def _apply_preview_theme(self) -> None:
        """현재 테마 색상을 미리보기의 모든 화면 요소에 적용합니다."""

        night = self.preview_theme == "night"
        background = COLORS["night"] if night else COLORS["paper"]
        alternate = COLORS["night_alt"] if night else COLORS["paper_alt"]
        heading = "#edf4f1" if night else COLORS["ink"]
        muted = "#718a87" if night else "#8e8d85"

        self.preview_pane.configure(background=background)
        self.preview_header.configure(background=background)
        self.preview_label_group.configure(background=background)
        self.preview_eyebrow.configure(background=background)
        self.preview_title.configure(background=background, foreground=heading)
        self.live_label.configure(background=background)
        self.preview_frame.configure(background=background)
        self.preview.configure(background=background)
        self.preview_footer.configure(background=alternate)
        self.reading_label.configure(background=alternate, foreground=muted)
        self.instant_label.configure(background=alternate, foreground=muted)
        self._configure_preview_tags()
        self._schedule_render()

    def focus_editor(self) -> None:
        """작성 영역을 표시하고 키보드 포커스를 편집기 본문으로 이동합니다."""

        if self.preview_only:
            self.preview_only = False
            self._apply_preview_mode()
            self._schedule_autosave()
        self.editor.focus_set()

    def toggle_editor_wrap(self) -> None:
        """편집기의 자동 줄바꿈과 가로 스크롤 표시를 함께 전환합니다.

        긴 문장을 창 폭에 맞춰 읽을 때는 줄바꿈을 사용하고 원문 한 줄을
        유지해야 할 때는 가로 스크롤 방식으로 즉시 바꿀 수 있습니다.
        """

        self.editor_wrap = not self.editor_wrap
        if self.editor_wrap:
            self.editor.configure(wrap=WORD)
            self.editor_xscroll.pack_forget()
        else:
            self.editor.configure(wrap="none")
            self.editor_xscroll.pack(side=BOTTOM, fill="x")
        self.save_state_var.set(
            "편집기 줄바꿈 켜짐"
            if self.editor_wrap
            else "편집기 줄바꿈 꺼짐"
        )

    def adjust_content_zoom(self, amount: int) -> None:
        """편집기와 미리보기의 문서 글자 크기를 한 단계 조절합니다.

        -3단계부터 +6단계 사이로 제한해 화면이 지나치게 작거나 커지는
        것을 막고 변경 즉시 모든 마크다운 서식에 반영합니다.
        """

        next_zoom = max(-3, min(6, self.content_zoom + amount))
        if next_zoom == self.content_zoom:
            self.root.bell()
            return
        self.content_zoom = next_zoom
        self._apply_content_zoom()

    def reset_content_zoom(self) -> None:
        """편집기와 미리보기 문서 글자 크기를 기본 단계로 되돌립니다."""

        self.content_zoom = 0
        self._apply_content_zoom()

    def _apply_content_zoom(self) -> None:
        """현재 확대 단계를 관련 글꼴 객체와 미리보기 태그에 적용합니다.

        Tk 글꼴 객체를 재사용해 문서 내용을 다시 만들지 않고 화면의
        편집기, 제목, 본문, 코드 글자 크기를 한 번에 갱신합니다.
        """

        zoom = self.content_zoom
        self.font_title.configure(size=max(14, 25 + zoom * 2))
        self.font_h2.configure(size=max(12, 18 + zoom))
        self.font_h3.configure(size=max(10, 14 + zoom))
        self.font_bold.configure(size=max(9, 12 + zoom))
        self.font_italic.configure(size=max(9, 12 + zoom))
        self.font_strike.configure(size=max(9, 12 + zoom))
        self.font_body.configure(size=max(9, 12 + zoom))
        self.font_mono.configure(size=max(8, 11 + zoom))
        self.font_code.configure(size=max(8, 10 + zoom))
        self._configure_preview_tags()
        self.save_state_var.set(f"문서 글자 크기 {100 + zoom * 10}%")

    def close(self) -> None:
        """저장 여부를 확인하고 자동 복구 세션을 기록한 뒤 창을 닫습니다."""

        if not self._confirm_replace():
            return
        if self.render_job is not None:
            self.root.after_cancel(self.render_job)
        if self.autosave_job is not None:
            self.root.after_cancel(self.autosave_job)
        self._write_session()
        self.root.destroy()


def run_self_test() -> int:
    """GUI를 열지 않고 핵심 마크다운 분석 기능을 점검합니다.

    앱 패키징이나 자동 검사에서 제목, 표, 체크박스, 코드 블록과 통계가
    정상 동작하는지 빠르게 확인할 때 사용합니다.
    """

    blocks = parse_blocks(SAMPLE_MARKDOWN)
    kinds = {block.kind for block in blocks}
    required = {"heading", "paragraph", "quote", "task", "table", "code", "rule"}
    assert required.issubset(kinds), f"빠진 블록 종류: {required - kinds}"
    assert safe_link("https://example.com") == "https://example.com"
    assert safe_link("javascript:alert(1)") is None
    characters, words, minutes = document_stats("# 테스트\n\n문서")
    assert characters > 0 and words == 3 and minutes == 1
    if sys.stdout is not None:
        print(f"Markview {APP_VERSION} self-test passed")
    return 0


def main() -> int:
    """명령행 인자를 확인하고 마크뷰 앱 또는 자체 검사를 실행합니다."""

    if "--self-test" in sys.argv:
        return run_self_test()
    enable_windows_dpi_awareness()
    root = Tk()
    app = MarkviewApp(root)
    initial_documents = [
        argument
        for argument in sys.argv[1:]
        if argument and not argument.startswith("-psn_")
    ]
    if initial_documents:
        root.after(0, app.open_documents, *initial_documents)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
