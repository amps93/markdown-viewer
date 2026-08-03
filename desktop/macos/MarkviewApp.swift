import AppKit
import SwiftUI
import UniformTypeIdentifiers

private let sampleMarkdown = """
# 생각을 쓰면, 문서가 됩니다.

마크뷰는 **마크다운에만 집중**할 수 있는 네이티브 macOS 앱입니다.
왼쪽에 쓰는 순간, 오른쪽에서 완성된 문서를 확인하세요.

> 좋은 문서는 생각을 방해하지 않는 공간에서 시작됩니다.

## 오늘 할 일

- [x] 마크뷰 열기
- [x] 첫 문장 적기
- [ ] 멋진 문서 완성하기

```swift
let message = "Write beautifully."
print(message)
```
"""

extension UTType {
    /// 마크뷰가 읽고 저장하는 Markdown 문서 형식을 정의합니다.
    /// macOS 파일 연결과 네이티브 문서 열기에서 공통으로 사용합니다.
    static var markviewMarkdown: UTType {
        UTType(
            importedAs: "net.daringfireball.markdown",
            conformingTo: .plainText
        )
    }
}

@MainActor
final class MarkdownStore: ObservableObject {
    @Published var text = sampleMarkdown {
        didSet {
            isDirty = text != savedText
        }
    }
    @Published var fileURL: URL?
    @Published var errorMessage: String?
    @Published private(set) var isDirty = false
    var confirmReplacement: (() -> Bool)?
    private var savedText = sampleMarkdown

    var documentTitle: String {
        fileURL?.deletingPathExtension().lastPathComponent ?? "제목 없는 문서"
    }

    /// 새 빈 문서로 편집기 상태를 초기화합니다.
    /// 표준 Command+N 메뉴와 상단 새 문서 버튼에서 사용할 수 있습니다.
    func newDocument() {
        guard !isDirty || confirmReplacement?() == true else { return }
        text = ""
        savedText = text
        isDirty = false
        fileURL = nil
    }

    /// 지정한 URL의 UTF-8 마크다운 문서를 현재 창에 불러옵니다.
    /// Finder에서 파일을 더블클릭하면 SwiftUI onOpenURL을 통해 호출됩니다.
    func open(_ url: URL) {
        guard !isDirty || confirmReplacement?() == true else { return }
        do {
            text = try String(contentsOf: url, encoding: .utf8)
            savedText = text
            isDirty = false
            fileURL = url
            NSApp.activate(ignoringOtherApps: true)
        } catch {
            errorMessage = "문서를 열 수 없습니다.\n\(error.localizedDescription)"
        }
    }

    /// macOS 파일 선택 창을 열고 사용자가 고른 문서를 불러옵니다.
    /// `.md`, `.markdown`, `.txt` 문서를 선택할 수 있습니다.
    func showOpenPanel() {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.markviewMarkdown, .plainText]
        panel.allowsMultipleSelection = false
        panel.canChooseDirectories = false
        if panel.runModal() == .OK, let url = panel.url {
            open(url)
        }
    }

    /// 현재 연결된 파일에 내용을 저장하거나 새 파일 위치를 요청합니다.
    /// 상단 저장 버튼과 Command+S 메뉴에서 호출됩니다.
    @discardableResult
    func save() -> Bool {
        guard let fileURL else {
            return saveAs()
        }
        return write(to: fileURL)
    }

    /// macOS 저장 창을 열어 새 마크다운 파일 경로를 선택합니다.
    /// 저장이 끝나면 해당 파일을 현재 문서로 연결합니다.
    @discardableResult
    func saveAs() -> Bool {
        let panel = NSSavePanel()
        panel.allowedContentTypes = [.markviewMarkdown]
        panel.nameFieldStringValue = "\(documentTitle).md"
        if panel.runModal() == .OK, let url = panel.url {
            fileURL = url
            return write(to: url)
        }
        return false
    }

    /// 현재 문자열을 지정한 URL에 UTF-8 형식으로 기록합니다.
    /// 쓰기 오류가 발생하면 빈 화면 대신 사용자에게 오류를 표시합니다.
    @discardableResult
    private func write(to url: URL) -> Bool {
        do {
            try text.write(to: url, atomically: true, encoding: .utf8)
            savedText = text
            isDirty = false
            return true
        } catch {
            errorMessage = "문서를 저장할 수 없습니다.\n\(error.localizedDescription)"
            return false
        }
    }

    /// 저장하지 않고 계속하기를 선택했을 때 현재 내용을 기준 상태로 표시합니다.
    /// 창 닫기와 앱 종료가 연달아 처리될 때 확인 창이 중복 표시되지 않게 합니다.
    func acceptDiscard() {
        savedText = text
        isDirty = false
    }
}

struct MarkdownBlock: Identifiable {
    enum Kind {
        case heading(Int)
        case paragraph
        case quote
        case code(String)
        case list(String)
        case task(Bool)
        case table
        case rule
    }

    let id = UUID()
    let kind: Kind
    let text: String
}

/// 표 헤더 아래의 대시 구분선인지 확인합니다.
/// 모든 셀이 세 개 이상의 대시와 선택적 콜론으로 구성되어야 합니다.
private func isTableDivider(_ line: String) -> Bool {
    let cells = line
        .trimmingCharacters(in: .whitespaces)
        .trimmingCharacters(in: CharacterSet(charactersIn: "|"))
        .split(separator: "|", omittingEmptySubsequences: false)
    guard !cells.isEmpty else { return false }
    return cells.allSatisfy { cell in
        let value = cell.trimmingCharacters(in: .whitespaces)
        return value.range(
            of: #"^:?-{3,}:?$"#,
            options: .regularExpression
        ) != nil
    }
}

/// 마크다운 표 한 줄을 공백이 정리된 셀 목록으로 바꿉니다.
/// 줄 앞뒤의 선택적 파이프는 결과에서 제외합니다.
private func splitTableRow(_ line: String) -> [String] {
    line
        .trimmingCharacters(in: .whitespaces)
        .trimmingCharacters(in: CharacterSet(charactersIn: "|"))
        .split(separator: "|", omittingEmptySubsequences: false)
        .map { $0.trimmingCharacters(in: .whitespaces) }
}

/// 마크다운 문자열을 네이티브 미리보기용 블록 배열로 분석합니다.
/// 제목, 문단, 인용문, 코드, 목록, 체크박스, 표와 구분선을 인식합니다.
private func parseMarkdownBlocks(_ markdown: String) -> [MarkdownBlock] {
    let lines = markdown
        .replacingOccurrences(of: "\r\n", with: "\n")
        .replacingOccurrences(of: "\r", with: "\n")
        .components(separatedBy: "\n")
    var blocks: [MarkdownBlock] = []
    var index = 0

    while index < lines.count {
        let rawLine = lines[index]
        let line = rawLine.trimmingCharacters(in: .whitespaces)
        if line.isEmpty {
            index += 1
            continue
        }

        if line.hasPrefix("```") {
            let language = String(line.dropFirst(3)).trimmingCharacters(in: .whitespaces)
            var codeLines: [String] = []
            index += 1
            while index < lines.count,
                  !lines[index].trimmingCharacters(in: .whitespaces).hasPrefix("```")
            {
                codeLines.append(lines[index])
                index += 1
            }
            if index < lines.count { index += 1 }
            blocks.append(
                MarkdownBlock(
                    kind: .code(language.isEmpty ? "text" : language),
                    text: codeLines.joined(separator: "\n")
                )
            )
            continue
        }

        if let headingMatch = line.firstMatch(of: /^(#{1,6})\s+(.+)$/) {
            blocks.append(
                MarkdownBlock(
                    kind: .heading(headingMatch.1.count),
                    text: String(headingMatch.2)
                )
            )
            index += 1
            continue
        }

        if line.range(
            of: #"^(---+|\*\*\*+|___+)$"#,
            options: .regularExpression
        ) != nil {
            blocks.append(MarkdownBlock(kind: .rule, text: ""))
            index += 1
            continue
        }

        if rawLine.contains("|"),
           index + 1 < lines.count,
           isTableDivider(lines[index + 1])
        {
            var rows = [splitTableRow(rawLine)]
            index += 2
            while index < lines.count, lines[index].contains("|") {
                rows.append(splitTableRow(lines[index]))
                index += 1
            }
            let columnCount = rows.map(\.count).max() ?? 0
            let widths = (0 ..< columnCount).map { column in
                rows.map { row in
                    column < row.count ? row[column].count : 0
                }.max() ?? 0
            }
            var renderedRows: [String] = []
            for (rowIndex, row) in rows.enumerated() {
                let padded = (0 ..< columnCount).map { column -> String in
                    let value = column < row.count ? row[column] : ""
                    return value.padding(
                        toLength: widths[column],
                        withPad: " ",
                        startingAt: 0
                    )
                }
                renderedRows.append(padded.joined(separator: "  │  "))
                if rowIndex == 0 {
                    renderedRows.append(
                        widths.map { String(repeating: "─", count: $0) }
                            .joined(separator: "──┼──")
                    )
                }
            }
            blocks.append(
                MarkdownBlock(
                    kind: .table,
                    text: renderedRows.joined(separator: "\n")
                )
            )
            continue
        }

        if line.hasPrefix(">") {
            var quotes: [String] = []
            while index < lines.count {
                let quoteLine = lines[index].trimmingCharacters(in: .whitespaces)
                guard quoteLine.hasPrefix(">") else { break }
                quotes.append(
                    String(quoteLine.dropFirst())
                        .trimmingCharacters(in: .whitespaces)
                )
                index += 1
            }
            blocks.append(
                MarkdownBlock(kind: .quote, text: quotes.joined(separator: "\n"))
            )
            continue
        }

        if let taskMatch = line.firstMatch(
            of: /^[-+*]\s+\[([ xX])\]\s+(.+)$/
        ) {
            blocks.append(
                MarkdownBlock(
                    kind: .task(String(taskMatch.1).lowercased() == "x"),
                    text: String(taskMatch.2)
                )
            )
            index += 1
            continue
        }

        if let listMatch = line.firstMatch(of: /^([-+*]|\d+[.)])\s+(.+)$/) {
            let marker = String(listMatch.1)
            blocks.append(
                MarkdownBlock(
                    kind: .list(marker.first?.isNumber == true ? marker : "•"),
                    text: String(listMatch.2)
                )
            )
            index += 1
            continue
        }

        var paragraph = [line]
        index += 1
        while index < lines.count {
            let next = lines[index].trimmingCharacters(in: .whitespaces)
            if next.isEmpty
                || next.hasPrefix("#")
                || next.hasPrefix("```")
                || next.hasPrefix(">")
                || next.range(
                    of: #"^([-+*]\s+|\d+[.)]\s+)"#,
                    options: .regularExpression
                ) != nil
            {
                break
            }
            if lines[index].contains("|"),
               index + 1 < lines.count,
               isTableDivider(lines[index + 1])
            {
                break
            }
            paragraph.append(next)
            index += 1
        }
        blocks.append(
            MarkdownBlock(
                kind: .paragraph,
                text: paragraph.joined(separator: "\n")
            )
        )
    }

    return blocks
}

/// 인라인 마크다운을 SwiftUI가 표시할 수 있는 AttributedString으로 변환합니다.
/// 변환에 실패하면 원문을 그대로 반환해 내용이 사라지지 않게 합니다.
private func attributedMarkdown(_ source: String) -> AttributedString {
    let options = AttributedString.MarkdownParsingOptions(
        interpretedSyntax: .inlineOnlyPreservingWhitespace
    )
    return (try? AttributedString(markdown: source, options: options))
        ?? AttributedString(source)
}

/// 마크다운 인라인 서식을 유지하면서 검색어와 일치하는 모든 문구를 강조합니다.
/// 검색어가 비어 있으면 기존 미리보기와 같은 AttributedString을 반환합니다.
private func highlightedMarkdown(
    _ source: String,
    query: String,
    night: Bool
) -> AttributedString {
    var result = attributedMarkdown(source)
    guard !query.isEmpty else { return result }

    var searchStart = result.startIndex
    while searchStart < result.endIndex,
          let range = result[searchStart...].range(
              of: query,
              options: [.caseInsensitive, .diacriticInsensitive]
          )
    {
        result[range].backgroundColor = night
            ? NSColor.systemOrange.withAlphaComponent(0.72)
            : NSColor.systemYellow.withAlphaComponent(0.72)
        result[range].foregroundColor = NSColor.labelColor
        searchStart = range.upperBound
    }
    return result
}

private struct SearchMatchAnchor: NSViewRepresentable {
    let active: Bool

    /// 검색 결과 블록의 위치를 나타내는 투명 AppKit 기준점을 생성합니다.
    /// 활성 결과가 바뀌면 이 기준점을 이용해 네이티브 스크롤뷰를 이동합니다.
    func makeNSView(context: Context) -> NSView {
        NSView(frame: .zero)
    }

    /// 현재 검색 결과가 활성화되면 해당 블록이 보이도록 자동 스크롤합니다.
    /// 상위 NSScrollView를 찾아 편집창과 같은 네이티브 스크롤 동작을 사용합니다.
    func updateNSView(_ nsView: NSView, context: Context) {
        guard active else { return }
        DispatchQueue.main.async {
            nsView.scrollToVisible(nsView.bounds)
        }
    }
}

private struct NativeVerticalScrollView<Content: View>: NSViewRepresentable {
    let content: Content
    let knobStyle: NSScroller.KnobStyle
    @Binding var scrollProgress: CGFloat

    final class Coordinator {
        private var scrollObserver: NSObjectProtocol?
        private var scrollProgress: Binding<CGFloat>
        private var isRestoringPosition = false

        /// 미리보기의 상대 스크롤 위치를 공유할 바인딩으로 감시 객체를 만듭니다.
        /// 화면 모드가 바뀌어 스크롤뷰가 다시 생성돼도 같은 위치를 복원할 때 사용합니다.
        init(scrollProgress: Binding<CGFloat>) {
            self.scrollProgress = scrollProgress
        }

        /// SwiftUI 상태 갱신 시 최신 상대 스크롤 위치 바인딩을 연결합니다.
        /// 기존 NSScrollView를 유지하면서도 이후 스크롤 값을 올바른 상태에 기록합니다.
        func updateScrollProgress(_ scrollProgress: Binding<CGFloat>) {
            self.scrollProgress = scrollProgress
        }

        /// 공유된 상대 위치가 현재 위치와 다르면 미리보기에 적용합니다.
        /// 편집기에서 스크롤할 때 불필요한 재귀 알림 없이 미리보기를 이동합니다.
        func applySharedPosition(in scrollView: NSScrollView) {
            let maximumOffset = max(
                (scrollView.documentView?.bounds.height ?? 0)
                    - scrollView.contentView.bounds.height,
                0
            )
            let currentProgress = maximumOffset > 0
                ? scrollView.contentView.bounds.origin.y / maximumOffset
                : 0
            let targetProgress = min(max(scrollProgress.wrappedValue, 0), 1)
            guard abs(currentProgress - targetProgress) > 0.002 else { return }
            isRestoringPosition = true
            scrollView.contentView.scroll(
                to: NSPoint(x: 0, y: maximumOffset * targetProgress)
            )
            scrollView.reflectScrolledClipView(scrollView.contentView)
            isRestoringPosition = false
        }

        /// 미리보기의 실제 스크롤 위치 변화를 감시합니다.
        /// 위치가 움직이는 동안 네이티브 스크롤바가 확실히 표시되게 합니다.
        func observeScrolling(in scrollView: NSScrollView) {
            scrollView.contentView.postsBoundsChangedNotifications = true
            scrollObserver = NotificationCenter.default.addObserver(
                forName: NSView.boundsDidChangeNotification,
                object: scrollView.contentView,
                queue: .main
            ) { [weak self, weak scrollView] _ in
                guard let self, let scrollView else { return }
                scrollView.flashScrollers()
                guard !self.isRestoringPosition else { return }
                let maximumOffset = max(
                    (scrollView.documentView?.bounds.height ?? 0)
                        - scrollView.contentView.bounds.height,
                    0
                )
                guard maximumOffset > 0 else { return }
                self.scrollProgress.wrappedValue = min(
                    max(scrollView.contentView.bounds.origin.y / maximumOffset, 0),
                    1
                )
            }
        }

        /// 새로 생성된 미리보기를 저장된 문서 상대 위치로 이동합니다.
        /// 레이아웃이 끝난 다음 호출해 분할 보기와 전체 보기의 높이 차이도 반영합니다.
        func restoreScrolling(in scrollView: NSScrollView) {
            isRestoringPosition = true
            DispatchQueue.main.async { [weak self, weak scrollView] in
                guard let self, let scrollView else { return }
                scrollView.documentView?.layoutSubtreeIfNeeded()
                scrollView.layoutSubtreeIfNeeded()
                self.applySharedPosition(in: scrollView)
                self.isRestoringPosition = false
            }
        }

        /// 뷰가 해제될 때 등록한 스크롤 위치 감시도 함께 정리합니다.
        /// 테스트용 창을 반복해서 열어도 불필요한 감시가 남지 않습니다.
        deinit {
            if let scrollObserver {
                NotificationCenter.default.removeObserver(scrollObserver)
            }
        }
    }

    /// 미리보기 내용을 macOS 네이티브 세로 스크롤 영역으로 구성합니다.
    /// 호출부에서는 일반 SwiftUI 뷰를 클로저로 전달하면 됩니다.
    init(
        knobStyle: NSScroller.KnobStyle,
        scrollProgress: Binding<CGFloat>,
        @ViewBuilder content: () -> Content
    ) {
        self.knobStyle = knobStyle
        self._scrollProgress = scrollProgress
        self.content = content()
    }

    /// 네이티브 스크롤 위치 변화를 연결할 Coordinator를 생성합니다.
    /// NSScrollView가 유지되는 동안 하나의 감시 객체를 재사용합니다.
    func makeCoordinator() -> Coordinator {
        Coordinator(scrollProgress: $scrollProgress)
    }

    /// 편집창과 같은 AppKit 오버레이 스크롤바를 가진 NSScrollView를 생성합니다.
    /// 콘텐츠가 화면보다 길 때 스크롤 중 막대가 나타나고 이후 자동으로 숨습니다.
    func makeNSView(context: Context) -> NSScrollView {
        let scrollView = NSScrollView()
        scrollView.drawsBackground = false
        scrollView.borderType = .noBorder
        scrollView.hasVerticalScroller = true
        scrollView.hasHorizontalScroller = false
        scrollView.autohidesScrollers = true
        scrollView.scrollerStyle = .overlay
        scrollView.scrollerKnobStyle = knobStyle
        scrollView.verticalScrollElasticity = .automatic
        scrollView.horizontalScrollElasticity = .none

        let hostingView = NSHostingView(rootView: content)
        hostingView.translatesAutoresizingMaskIntoConstraints = false
        scrollView.documentView = hostingView
        NSLayoutConstraint.activate([
            hostingView.leadingAnchor.constraint(
                equalTo: scrollView.contentView.leadingAnchor
            ),
            hostingView.trailingAnchor.constraint(
                equalTo: scrollView.contentView.trailingAnchor
            ),
            hostingView.topAnchor.constraint(
                equalTo: scrollView.contentView.topAnchor
            ),
            hostingView.widthAnchor.constraint(
                equalTo: scrollView.contentView.widthAnchor
            ),
        ])
        context.coordinator.observeScrolling(in: scrollView)
        context.coordinator.restoreScrolling(in: scrollView)
        return scrollView
    }

    /// 문서 편집이나 테마 변경 시 기존 스크롤 위치를 유지하며 내용을 갱신합니다.
    /// NSScrollView를 다시 만들지 않아 편집창과 동일한 스크롤 동작이 이어집니다.
    func updateNSView(_ scrollView: NSScrollView, context: Context) {
        guard let hostingView = scrollView.documentView
            as? NSHostingView<Content>
        else { return }
        hostingView.rootView = content
        hostingView.invalidateIntrinsicContentSize()
        scrollView.scrollerKnobStyle = knobStyle
        context.coordinator.updateScrollProgress($scrollProgress)
        context.coordinator.applySharedPosition(in: scrollView)
    }
}

private struct EditorScrollBridge: NSViewRepresentable {
    @Binding var scrollProgress: CGFloat

    final class Coordinator {
        private var scrollObserver: NSObjectProtocol?
        private weak var scrollView: NSScrollView?
        private var scrollProgress: Binding<CGFloat>
        private var isApplyingPosition = false

        /// 편집기의 상대 스크롤 위치를 공유할 바인딩으로 연결 객체를 만듭니다.
        /// TextEditor 내부 NSScrollView의 사용자 스크롤과 외부 동기화를 중계합니다.
        init(scrollProgress: Binding<CGFloat>) {
            self.scrollProgress = scrollProgress
        }

        /// SwiftUI가 전달한 최신 상대 위치 바인딩으로 연결 대상을 갱신합니다.
        /// 보기 상태가 변경된 뒤에도 같은 Coordinator가 올바른 값을 사용하게 합니다.
        func updateScrollProgress(_ scrollProgress: Binding<CGFloat>) {
            self.scrollProgress = scrollProgress
        }

        /// 현재 창에서 NSTextView를 담은 편집기 스크롤뷰를 찾아 감시합니다.
        /// SwiftUI가 TextEditor를 구성한 다음 호출하면 내부 AppKit 뷰에 연결됩니다.
        func connect(from markerView: NSView) {
            guard let contentView = markerView.window?.contentView,
                  let candidate = findEditorScrollView(in: contentView)
            else { return }
            if scrollView !== candidate {
                if let scrollObserver {
                    NotificationCenter.default.removeObserver(scrollObserver)
                }
                scrollView = candidate
                candidate.contentView.postsBoundsChangedNotifications = true
                scrollObserver = NotificationCenter.default.addObserver(
                    forName: NSView.boundsDidChangeNotification,
                    object: candidate.contentView,
                    queue: .main
                ) { [weak self, weak candidate] _ in
                    guard let self, let candidate,
                          !self.isApplyingPosition else { return }
                    let maximumOffset = max(
                        (candidate.documentView?.bounds.height ?? 0)
                            - candidate.contentView.bounds.height,
                        0
                    )
                    guard maximumOffset > 0 else { return }
                    self.scrollProgress.wrappedValue = min(
                        max(candidate.contentView.bounds.origin.y / maximumOffset, 0),
                        1
                    )
                }
            }
            applySharedPosition()
        }

        /// 외부에서 바뀐 상대 위치를 편집기 NSScrollView에 적용합니다.
        /// 미리보기에서 스크롤했을 때 같은 문서 진행률로 편집기를 이동합니다.
        func applySharedPosition() {
            guard let scrollView else { return }
            let maximumOffset = max(
                (scrollView.documentView?.bounds.height ?? 0)
                    - scrollView.contentView.bounds.height,
                0
            )
            let currentProgress = maximumOffset > 0
                ? scrollView.contentView.bounds.origin.y / maximumOffset
                : 0
            let targetProgress = min(max(scrollProgress.wrappedValue, 0), 1)
            guard abs(currentProgress - targetProgress) > 0.002 else { return }
            isApplyingPosition = true
            scrollView.contentView.scroll(
                to: NSPoint(x: 0, y: maximumOffset * targetProgress)
            )
            scrollView.reflectScrolledClipView(scrollView.contentView)
            isApplyingPosition = false
        }

        /// 뷰 계층에서 실제 편집용 NSTextView를 소유한 스크롤뷰를 찾습니다.
        /// 검색창 같은 NSTextField는 제외하고 TextEditor 내부 뷰만 반환합니다.
        private func findEditorScrollView(in view: NSView) -> NSScrollView? {
            if let scrollView = view as? NSScrollView,
               scrollView.documentView is NSTextView {
                return scrollView
            }
            for subview in view.subviews {
                if let found = findEditorScrollView(in: subview) {
                    return found
                }
            }
            return nil
        }

        /// 편집기 감시 객체가 해제될 때 등록한 알림도 함께 제거합니다.
        /// 창을 다시 열어도 이전 스크롤 감시가 중복 실행되지 않게 합니다.
        deinit {
            if let scrollObserver {
                NotificationCenter.default.removeObserver(scrollObserver)
            }
        }
    }

    /// TextEditor와 함께 배치할 투명한 AppKit 표식 뷰를 생성합니다.
    /// 표식 자체는 화면에 그리지 않고 내부 편집기 스크롤뷰 탐색에만 사용합니다.
    func makeNSView(context: Context) -> NSView {
        NSView(frame: .zero)
    }

    /// 최신 바인딩 위치를 편집기 스크롤뷰에 연결하고 적용합니다.
    /// 미리보기에서 위치가 바뀔 때 SwiftUI 갱신을 통해 양방향 동기화합니다.
    func updateNSView(_ nsView: NSView, context: Context) {
        context.coordinator.updateScrollProgress($scrollProgress)
        DispatchQueue.main.async {
            context.coordinator.connect(from: nsView)
        }
    }

    /// TextEditor 내부 스크롤을 감시할 Coordinator를 생성합니다.
    /// 하나의 편집기 생명주기 동안 같은 감시 객체를 재사용합니다.
    func makeCoordinator() -> Coordinator {
        Coordinator(scrollProgress: $scrollProgress)
    }
}

@main
@MainActor
final class MarkviewApplication: NSObject, NSApplicationDelegate, NSWindowDelegate {
    let store = MarkdownStore()
    private var window: NSWindow?

    /// AppKit 애플리케이션과 델리게이트를 직접 연결해 마크뷰를 시작합니다.
    /// SwiftUI Scene 생성 여부와 관계없이 Finder 문서 열기 이벤트를 받을 수 있습니다.
    static func main() {
        let application = NSApplication.shared
        let delegate = MarkviewApplication()
        application.delegate = delegate
        application.setActivationPolicy(.regular)
        delegate.configureMainMenu()
        application.finishLaunching()
        application.run()
        withExtendedLifetime(delegate) {}
    }

    /// 앱 실행이 끝나면 네이티브 편집기 창을 생성해 화면에 표시합니다.
    /// Finder가 파일 없이 앱만 실행한 경우에도 빈 화면이 생기지 않게 합니다.
    func applicationDidFinishLaunching(_ notification: Notification) {
        store.confirmReplacement = { [weak self] in
            self?.confirmSaveIfNeeded() ?? false
        }
        showWindow()
    }

    /// Finder가 마크다운 파일을 앱으로 전달하면 파일을 읽고 창을 앞으로 가져옵니다.
    /// 여러 파일이 한 번에 전달된 경우 현재 단일 창 구조에 맞춰 첫 파일을 엽니다.
    func application(
        _ sender: NSApplication,
        openFiles filenames: [String]
    ) {
        showWindow()
        guard let filename = filenames.first else {
            sender.reply(toOpenOrPrint: .failure)
            return
        }
        store.open(URL(fileURLWithPath: filename))
        sender.reply(toOpenOrPrint: .success)
    }

    /// 최신 macOS가 URL 배열로 전달하는 문서 열기 이벤트를 처리합니다.
    /// Finder의 더블클릭과 `open 파일.md` 실행 모두 같은 문서 로더로 연결합니다.
    func application(
        _ application: NSApplication,
        open urls: [URL]
    ) {
        showWindow()
        if let url = urls.first {
            store.open(url)
        }
    }

    /// 단일 파일 경로로 전달되는 이전 형식의 열기 이벤트를 처리합니다.
    /// 파일을 정상적으로 읽었는지 macOS에 Bool 결과로 알려줍니다.
    func application(
        _ sender: NSApplication,
        openFile filename: String
    ) -> Bool {
        showWindow()
        store.open(URL(fileURLWithPath: filename))
        return store.errorMessage == nil
    }

    /// Dock 아이콘을 다시 눌렀을 때 기존 창을 앞으로 가져옵니다.
    /// 창이 아직 생성되지 않은 예외 상황이면 새 창을 먼저 만듭니다.
    func applicationShouldHandleReopen(
        _ sender: NSApplication,
        hasVisibleWindows flag: Bool
    ) -> Bool {
        showWindow()
        return true
    }

    /// 마지막 편집기 창을 닫으면 앱 프로세스도 함께 종료할지 결정합니다.
    /// 다시 실행할 때 깨끗한 파일 열기 이벤트를 받도록 종료하도록 설정합니다.
    func applicationShouldTerminateAfterLastWindowClosed(
        _ sender: NSApplication
    ) -> Bool {
        true
    }

    /// 앱 종료 요청 전에 저장되지 않은 변경 내용을 처리할지 확인합니다.
    /// 저장, 저장 안 함, 취소 중 사용자가 선택한 결과를 macOS 종료 흐름에 반영합니다.
    func applicationShouldTerminate(
        _ sender: NSApplication
    ) -> NSApplication.TerminateReply {
        confirmSaveIfNeeded() ? .terminateNow : .terminateCancel
    }

    /// 창의 닫기 버튼을 눌렀을 때 저장 여부 확인 결과에 따라 닫기를 허용합니다.
    /// 저장 창을 취소하거나 확인 창에서 취소하면 현재 창을 그대로 유지합니다.
    func windowShouldClose(_ sender: NSWindow) -> Bool {
        confirmSaveIfNeeded()
    }

    /// SwiftUI 편집 화면을 담는 NSWindow를 필요할 때 한 번 생성하고 표시합니다.
    /// 파일 열기 이벤트가 SwiftUI Scene보다 먼저 와도 실제 창이 반드시 나타납니다.
    func showWindow() {
        if window == nil {
            let workspace = MarkviewWorkspace(store: store)
                .frame(minWidth: 920, minHeight: 620)
                .alert(
                    "마크뷰",
                    isPresented: Binding(
                        get: { self.store.errorMessage != nil },
                        set: { shown in
                            if !shown { self.store.errorMessage = nil }
                        }
                    )
                ) {
                    Button("확인", role: .cancel) {
                        self.store.errorMessage = nil
                    }
                } message: {
                    Text(self.store.errorMessage ?? "")
                }

            let created = NSWindow(
                contentRect: NSRect(x: 0, y: 0, width: 1180, height: 760),
                styleMask: [
                    .titled,
                    .closable,
                    .miniaturizable,
                    .resizable,
                    .fullSizeContentView,
                ],
                backing: .buffered,
                defer: false
            )
            created.title = "마크뷰 — 마크다운 편집기"
            created.titlebarAppearsTransparent = true
            created.minSize = NSSize(width: 920, height: 620)
            created.setFrameAutosaveName("MarkviewMainWindow")
            created.contentView = NSHostingView(rootView: workspace)
            created.delegate = self
            created.center()
            window = created
        }

        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    /// 마크뷰, 파일, 편집, 보기 메뉴와 표준 단축키를 구성합니다.
    /// 네이티브 메뉴 항목은 편집기 상태와 파일 열기·저장 동작에 연결됩니다.
    private func configureMainMenu() {
        let mainMenu = NSMenu()

        let applicationItem = NSMenuItem()
        let applicationMenu = NSMenu()
        applicationItem.submenu = applicationMenu
        applicationMenu.addItem(
            withTitle: "마크뷰 정보",
            action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)),
            keyEquivalent: ""
        )
        applicationMenu.addItem(.separator())
        applicationMenu.addItem(
            withTitle: "마크뷰 종료",
            action: #selector(NSApplication.terminate(_:)),
            keyEquivalent: "q"
        )
        mainMenu.addItem(applicationItem)

        let fileItem = NSMenuItem()
        let fileMenu = NSMenu(title: "파일")
        fileItem.submenu = fileMenu
        fileMenu.addItem(
            makeMenuItem(
                title: "새 문서",
                action: #selector(newDocument(_:)),
                keyEquivalent: "n"
            )
        )
        fileMenu.addItem(
            makeMenuItem(
                title: "열기…",
                action: #selector(openDocument(_:)),
                keyEquivalent: "o"
            )
        )
        fileMenu.addItem(.separator())
        fileMenu.addItem(
            makeMenuItem(
                title: "저장",
                action: #selector(saveDocument(_:)),
                keyEquivalent: "s"
            )
        )
        let saveAsItem = makeMenuItem(
            title: "다른 이름으로 저장…",
            action: #selector(saveDocumentAs(_:)),
            keyEquivalent: "s"
        )
        saveAsItem.keyEquivalentModifierMask = [.command, .shift]
        fileMenu.addItem(saveAsItem)
        mainMenu.addItem(fileItem)

        let editItem = NSMenuItem()
        let editMenu = NSMenu(title: "편집")
        editItem.submenu = editMenu
        editMenu.addItem(
            withTitle: "실행 취소",
            action: Selector(("undo:")),
            keyEquivalent: "z"
        )
        editMenu.addItem(
            withTitle: "다시 실행",
            action: Selector(("redo:")),
            keyEquivalent: "Z"
        )
        editMenu.addItem(.separator())
        editMenu.addItem(
            withTitle: "오려두기",
            action: #selector(NSText.cut(_:)),
            keyEquivalent: "x"
        )
        editMenu.addItem(
            withTitle: "복사",
            action: #selector(NSText.copy(_:)),
            keyEquivalent: "c"
        )
        editMenu.addItem(
            withTitle: "붙여넣기",
            action: #selector(NSText.paste(_:)),
            keyEquivalent: "v"
        )
        editMenu.addItem(
            withTitle: "전체 선택",
            action: #selector(NSText.selectAll(_:)),
            keyEquivalent: "a"
        )
        editMenu.addItem(.separator())
        editMenu.addItem(
            makeMenuItem(
                title: "찾기 및 바꾸기…",
                action: #selector(showFindInterface(_:)),
                keyEquivalent: "f"
            )
        )
        editMenu.addItem(
            makeMenuItem(
                title: "다음 찾기",
                action: #selector(findNext(_:)),
                keyEquivalent: "g"
            )
        )
        let findPreviousItem = makeMenuItem(
            title: "이전 찾기",
            action: #selector(findPrevious(_:)),
            keyEquivalent: "G"
        )
        findPreviousItem.keyEquivalentModifierMask = [.command, .shift]
        editMenu.addItem(findPreviousItem)
        mainMenu.addItem(editItem)

        let viewItem = NSMenuItem()
        let viewMenu = NSMenu(title: "보기")
        viewItem.submenu = viewMenu
        viewMenu.addItem(
            makeMenuItem(
                title: "미리보기만 보기",
                action: #selector(togglePreviewOnly(_:)),
                keyEquivalent: "2"
            )
        )
        viewMenu.addItem(
            makeMenuItem(
                title: "스크롤 동기화 전환",
                action: #selector(toggleScrollSync(_:)),
                keyEquivalent: ""
            )
        )
        viewMenu.addItem(
            makeMenuItem(
                title: "편집기에 포커스",
                action: #selector(focusEditor(_:)),
                keyEquivalent: "1"
            )
        )
        mainMenu.addItem(viewItem)

        NSApp.mainMenu = mainMenu
    }

    /// 델리게이트 메서드를 호출하는 네이티브 메뉴 항목을 만듭니다.
    /// 생성된 항목의 대상은 현재 애플리케이션 델리게이트로 고정됩니다.
    private func makeMenuItem(
        title: String,
        action: Selector,
        keyEquivalent: String
    ) -> NSMenuItem {
        let item = NSMenuItem(
            title: title,
            action: action,
            keyEquivalent: keyEquivalent
        )
        item.target = self
        return item
    }

    /// 현재 화면에 맞는 찾기 인터페이스를 열도록 작업 화면에 요청합니다.
    /// 미리보기 전용이면 미리보기 검색창을, 편집 중이면 기본 찾기·바꾸기를 엽니다.
    @objc private func showFindInterface(_ sender: Any?) {
        NotificationCenter.default.post(
            name: .showMarkviewFindInterface,
            object: nil
        )
    }

    /// 현재 검색의 다음 결과로 이동하도록 작업 화면에 요청합니다.
    /// 미리보기 검색과 편집기 기본 찾기가 동일한 Command+G를 공유합니다.
    @objc private func findNext(_ sender: Any?) {
        NotificationCenter.default.post(
            name: .findNextInMarkview,
            object: nil
        )
    }

    /// 현재 검색의 이전 결과로 이동하도록 작업 화면에 요청합니다.
    /// 미리보기 검색과 편집기 기본 찾기가 동일한 Command+Shift+G를 공유합니다.
    @objc private func findPrevious(_ sender: Any?) {
        NotificationCenter.default.post(
            name: .findPreviousInMarkview,
            object: nil
        )
    }

    /// 새 문서 메뉴 동작으로 편집 내용을 비우고 창을 표시합니다.
    /// Command+N 단축키에서도 동일하게 호출됩니다.
    @objc private func newDocument(_ sender: Any?) {
        store.newDocument()
        showWindow()
    }

    /// 파일 열기 패널을 표시해 사용자가 선택한 마크다운을 불러옵니다.
    /// Command+O 단축키에서도 동일하게 호출됩니다.
    @objc private func openDocument(_ sender: Any?) {
        showWindow()
        store.showOpenPanel()
    }

    /// 현재 문서를 기존 경로에 저장합니다.
    /// 아직 경로가 없다면 저장 위치 선택 창으로 이어집니다.
    @objc private func saveDocument(_ sender: Any?) {
        store.save()
    }

    /// 현재 문서를 사용자가 지정한 새 경로에 저장합니다.
    /// Command+Shift+S 단축키에서도 동일하게 호출됩니다.
    @objc private func saveDocumentAs(_ sender: Any?) {
        store.saveAs()
    }

    /// 작성 영역을 숨기거나 다시 표시하도록 미리보기 전용 모드를 전환합니다.
    /// Command+2 단축키와 상단 전환 버튼이 같은 상태를 사용합니다.
    @objc private func togglePreviewOnly(_ sender: Any?) {
        showWindow()
        NotificationCenter.default.post(
            name: .toggleMarkviewPreviewOnly,
            object: nil
        )
    }

    /// 편집기와 미리보기의 양방향 스크롤 동기화를 전환합니다.
    /// 보기 메뉴에서 실행하면 현재 작업 화면의 저장된 설정이 바뀝니다.
    @objc private func toggleScrollSync(_ sender: Any?) {
        NotificationCenter.default.post(
            name: .toggleMarkviewScrollSync,
            object: nil
        )
    }

    /// 작성 화면을 복원하고 마크다운 편집기에 키보드 포커스를 보냅니다.
    /// Command+1 단축키에서도 동일하게 호출됩니다.
    @objc private func focusEditor(_ sender: Any?) {
        showWindow()
        NotificationCenter.default.post(
            name: .focusMarkviewEditor,
            object: nil
        )
    }

    /// 저장되지 않은 수정이 있으면 저장, 저장 안 함, 취소 선택 창을 표시합니다.
    /// 파일 저장까지 성공한 경우에만 문서 교체·창 닫기·앱 종료를 계속 허용합니다.
    private func confirmSaveIfNeeded() -> Bool {
        guard store.isDirty else { return true }

        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = "변경 내용을 저장할까요?"
        alert.informativeText = "\(store.documentTitle)의 변경 내용이 저장되지 않았습니다."
        alert.addButton(withTitle: "저장")
        alert.addButton(withTitle: "저장 안 함")
        alert.addButton(withTitle: "취소")

        switch alert.runModal() {
        case .alertFirstButtonReturn:
            return store.save()
        case .alertSecondButtonReturn:
            store.acceptDiscard()
            return true
        default:
            return false
        }
    }
}

extension Notification.Name {
    static let focusMarkviewEditor = Notification.Name("focusMarkviewEditor")
    static let toggleMarkviewPreviewOnly = Notification.Name(
        "toggleMarkviewPreviewOnly"
    )
    static let showMarkviewFindInterface = Notification.Name(
        "showMarkviewFindInterface"
    )
    static let findNextInMarkview = Notification.Name("findNextInMarkview")
    static let findPreviousInMarkview = Notification.Name(
        "findPreviousInMarkview"
    )
    static let toggleMarkviewScrollSync = Notification.Name(
        "toggleMarkviewScrollSync"
    )
}

struct MarkviewWorkspace: View {
    @ObservedObject var store: MarkdownStore
    @AppStorage("markview.previewTheme") private var nightPreview = false
    @AppStorage("markview.previewOnly") private var previewOnly = false
    @AppStorage("markview.scrollSync") private var scrollSyncEnabled = true
    @FocusState private var editorFocused: Bool
    @FocusState private var previewSearchFocused: Bool
    @State private var previewBlocks: [MarkdownBlock]
    @State private var displayedCharacterCount: Int
    @State private var displayedWordCount: Int
    @State private var previewRenderGeneration = 0
    @State private var previewSearchVisible = false
    @State private var previewSearchQuery = ""
    @State private var renderedPreviewSearchQuery = ""
    @State private var activePreviewMatch = 0
    @State private var previewSearchGeneration = 0
    @State private var previewScrollProgress: CGFloat = 0
    @State private var editorScrollProgress: CGFloat = 0

    /// 편집기 스크롤을 저장하고 동기화가 켜져 있으면 미리보기에 전달합니다.
    /// 왼쪽에서 시작한 스크롤을 문서 진행률 기준으로 오른쪽과 연결합니다.
    private var editorScrollBinding: Binding<CGFloat> {
        Binding(
            get: { editorScrollProgress },
            set: { progress in
                editorScrollProgress = progress
                if scrollSyncEnabled && !previewOnly {
                    previewScrollProgress = progress
                }
            }
        )
    }

    /// 미리보기 스크롤을 저장하고 동기화가 켜져 있으면 편집기에 전달합니다.
    /// 미리보기 전용 모드에서는 편집기 위치를 바꾸지 않고 읽던 위치만 유지합니다.
    private var previewScrollBinding: Binding<CGFloat> {
        Binding(
            get: { previewScrollProgress },
            set: { progress in
                previewScrollProgress = progress
                if scrollSyncEnabled && !previewOnly {
                    editorScrollProgress = progress
                }
            }
        )
    }

    /// 현재 문서로 최초 미리보기와 문서 통계를 한 번 생성합니다.
    /// 이후 입력은 짧게 지연해 여러 키 입력을 한 번의 렌더링으로 합칩니다.
    init(store: MarkdownStore) {
        self.store = store
        _previewBlocks = State(
            initialValue: parseMarkdownBlocks(store.text)
        )
        _displayedCharacterCount = State(initialValue: store.text.count)
        _displayedWordCount = State(
            initialValue: store.text.split(whereSeparator: \.isWhitespace).count
        )
    }

    private var documentTitle: String {
        store.documentTitle
    }

    private var wordCount: Int {
        displayedWordCount
    }

    private var readingMinutes: Int {
        max(1, Int(ceil(Double(wordCount) / 250.0)))
    }

    private var previewMatchingBlocks: [Int] {
        guard !renderedPreviewSearchQuery.isEmpty else { return [] }
        return previewBlocks.indices.filter { index in
            previewBlocks[index].text.range(
                of: renderedPreviewSearchQuery,
                options: [.caseInsensitive, .diacriticInsensitive]
            ) != nil
        }
    }

    /// 연속 입력이 끝난 뒤 최신 문서만 파싱해 미리보기와 통계를 갱신합니다.
    /// 0.12초 안에 새 입력이 들어오면 이전 예약 작업은 결과를 반영하지 않습니다.
    private func schedulePreviewRender(for markdown: String) {
        previewRenderGeneration += 1
        let generation = previewRenderGeneration

        DispatchQueue.main.asyncAfter(deadline: .now() + 0.12) {
            guard generation == previewRenderGeneration else { return }
            previewBlocks = parseMarkdownBlocks(markdown)
            displayedCharacterCount = markdown.count
            displayedWordCount = markdown
                .split(whereSeparator: \.isWhitespace)
                .count
        }
    }

    /// 창이 나타나는 시점의 실제 열린 문서를 미리보기에 즉시 반영합니다.
    /// 파일 열기 이벤트가 화면 생성보다 먼저 처리돼도 기본 예제가 남지 않게 합니다.
    private func synchronizePreviewImmediately() {
        previewRenderGeneration += 1
        previewBlocks = parseMarkdownBlocks(store.text)
        displayedCharacterCount = store.text.count
        displayedWordCount = store.text
            .split(whereSeparator: \.isWhitespace)
            .count
    }

    /// 양방향 스크롤 동기화를 켜거나 끄고 켤 때 현재 편집기 위치를 맞춥니다.
    /// 툴바와 보기 메뉴가 같은 설정을 사용하며 선택은 다음 실행에도 유지됩니다.
    private func toggleScrollSynchronization() {
        scrollSyncEnabled.toggle()
        if scrollSyncEnabled && !previewOnly {
            previewScrollProgress = editorScrollProgress
        }
    }

    /// 편집창에 포커스를 준 뒤 macOS 기본 찾기 동작을 실행합니다.
    /// 미리보기 전용이 아닐 때 기존 찾기 및 바꾸기 기능을 그대로 유지합니다.
    private func performEditorFind(_ action: NSTextFinder.Action) {
        editorFocused = true
        DispatchQueue.main.async {
            let sender = NSMenuItem()
            sender.tag = action.rawValue
            NSApp.sendAction(
                #selector(NSTextView.performTextFinderAction(_:)),
                to: nil,
                from: sender
            )
        }
    }

    /// 미리보기 검색창을 표시하고 검색어 입력란에 포커스를 둡니다.
    /// Command+F를 반복해 눌러도 기존 검색어와 현재 결과를 유지합니다.
    private func showPreviewSearch() {
        previewSearchVisible = true
        DispatchQueue.main.async {
            previewSearchFocused = true
        }
    }

    /// 미리보기 검색 결과를 앞이나 뒤로 순환하며 활성 결과를 변경합니다.
    /// 결과가 끝에 도달하면 반대쪽 끝으로 이어서 탐색합니다.
    private func movePreviewMatch(by offset: Int) {
        let count = previewMatchingBlocks.count
        guard count > 0 else { return }
        activePreviewMatch = (activePreviewMatch + offset + count) % count
    }

    /// 검색어 연속 입력이 멈춘 뒤 최신 검색어만 미리보기에 적용합니다.
    /// 긴 문서에서 키를 누를 때마다 전체 강조 화면을 다시 만드는 렉을 방지합니다.
    private func schedulePreviewSearch(for query: String) {
        previewSearchGeneration += 1
        let generation = previewSearchGeneration

        DispatchQueue.main.asyncAfter(deadline: .now() + 0.12) {
            guard generation == previewSearchGeneration else { return }
            renderedPreviewSearchQuery = query
            activePreviewMatch = 0
        }
    }

    /// 미리보기 검색창을 닫고 검색 강조 및 예약 작업을 모두 초기화합니다.
    /// 편집 화면으로 돌아간 뒤에도 숨은 검색 렌더링이 성능을 쓰지 않게 합니다.
    private func closePreviewSearch() {
        previewSearchGeneration += 1
        previewSearchVisible = false
        previewSearchFocused = false
        previewSearchQuery = ""
        renderedPreviewSearchQuery = ""
        activePreviewMatch = 0
    }

    var body: some View {
        VStack(spacing: 0) {
            topBar
            if previewOnly {
                previewPane
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                HSplitView {
                    editorPane
                        .frame(minWidth: 360)
                    previewPane
                        .frame(minWidth: 360)
                }
            }
        }
        .background(Color(hex: 0x112829))
        .onAppear {
            synchronizePreviewImmediately()
        }
        .onChange(of: store.text) { updatedText in
            schedulePreviewRender(for: updatedText)
        }
        .onChange(of: previewSearchQuery) { _ in
            schedulePreviewSearch(for: previewSearchQuery)
        }
        .onChange(of: previewOnly) { enabled in
            if !enabled {
                closePreviewSearch()
            }
        }
        .onReceive(
            NotificationCenter.default.publisher(for: .focusMarkviewEditor)
        ) { _ in
            previewOnly = false
            editorFocused = true
        }
        .onReceive(
            NotificationCenter.default.publisher(
                for: .toggleMarkviewPreviewOnly
            )
        ) { _ in
            previewOnly.toggle()
        }
        .onReceive(
            NotificationCenter.default.publisher(
                for: .toggleMarkviewScrollSync
            )
        ) { _ in
            toggleScrollSynchronization()
        }
        .onReceive(
            NotificationCenter.default.publisher(
                for: .showMarkviewFindInterface
            )
        ) { _ in
            if previewOnly {
                showPreviewSearch()
            } else {
                performEditorFind(.showFindInterface)
            }
        }
        .onReceive(
            NotificationCenter.default.publisher(for: .findNextInMarkview)
        ) { _ in
            if previewOnly {
                showPreviewSearch()
                movePreviewMatch(by: 1)
            } else {
                performEditorFind(.nextMatch)
            }
        }
        .onReceive(
            NotificationCenter.default.publisher(
                for: .findPreviousInMarkview
            )
        ) { _ in
            if previewOnly {
                showPreviewSearch()
                movePreviewMatch(by: -1)
            } else {
                performEditorFind(.previousMatch)
            }
        }
    }

    private var topBar: some View {
        HStack(spacing: 14) {
            Image(nsImage: NSApp.applicationIconImage)
                .resizable()
                .interpolation(.high)
                .frame(width: 42, height: 42)
                .clipShape(RoundedRectangle(cornerRadius: 10))
            Text("마크뷰")
                .font(.system(size: 18, weight: .bold))
                .foregroundStyle(.white)

            Spacer()

            VStack(spacing: 3) {
                Text(documentTitle)
                    .font(.system(size: 13, weight: .semibold))
                    .foregroundStyle(.white.opacity(0.92))
                Text("변경 내용은 macOS 문서에 저장됩니다")
                    .font(.system(size: 10))
                    .foregroundStyle(.white.opacity(0.46))
            }

            Spacer()

            Button {
                nightPreview.toggle()
            } label: {
                Label(
                    "테마",
                    systemImage: nightPreview
                        ? "sun.max.fill"
                        : "circle.lefthalf.filled"
                )
            }
            .buttonStyle(MarkviewToolbarButtonStyle())
            .help("미리보기 테마 전환")

            Button {
                previewOnly.toggle()
            } label: {
                Label(
                    previewOnly ? "작성 보기" : "미리보기만",
                    systemImage: previewOnly
                        ? "rectangle.split.2x1"
                        : "eye.fill"
                )
            }
            .buttonStyle(MarkviewToolbarButtonStyle())
            .help(
                previewOnly
                    ? "작성 영역과 미리보기를 함께 표시"
                    : "작성 영역을 숨기고 미리보기만 표시"
            )

            Button {
                toggleScrollSynchronization()
            } label: {
                Label(
                    scrollSyncEnabled ? "동기화 켬" : "동기화 끔",
                    systemImage: scrollSyncEnabled ? "link" : "link.badge.plus"
                )
            }
            .buttonStyle(MarkviewToolbarButtonStyle())
            .help("편집기와 미리보기 스크롤 동기화 전환")

            Button("열기") {
                store.showOpenPanel()
            }
            .buttonStyle(MarkviewToolbarButtonStyle())

            Button("저장") {
                store.save()
            }
            .buttonStyle(MarkviewToolbarButtonStyle(primary: true))
        }
        .padding(.horizontal, 24)
        .frame(height: 74)
        .background(Color(hex: 0x112829))
    }

    private var editorPane: some View {
        VStack(spacing: 0) {
            PaneHeader(eyebrow: "MARKDOWN", title: "작성", dark: true)

            TextEditor(text: $store.text)
                .font(.system(size: 13, design: .monospaced))
                .foregroundStyle(Color(hex: 0xCCDAD6))
                .scrollContentBackground(.hidden)
                .background(Color(hex: 0x172F30))
                .padding(.horizontal, 24)
                .padding(.vertical, 18)
                .focused($editorFocused)
                .background(
                    EditorScrollBridge(scrollProgress: editorScrollBinding)
                )

            HStack(spacing: 8) {
                Circle()
                    .fill(Color(hex: 0x27AD85))
                    .frame(width: 6, height: 6)
                Text("Markdown")
                Spacer()
                Text("\(displayedCharacterCount.formatted())자")
                Text("·")
                Text("\(wordCount.formatted())단어")
            }
            .font(.system(size: 10, design: .monospaced))
            .foregroundStyle(Color(hex: 0x6F8E8A))
            .padding(.horizontal, 24)
            .frame(height: 38)
            .background(Color(hex: 0x1B3839))
        }
        .background(Color(hex: 0x172F30))
    }

    private var previewPane: some View {
        let background = nightPreview
            ? Color(hex: 0x0F2425)
            : Color(hex: 0xF7F6F0)
        let foreground = nightPreview
            ? Color(hex: 0xB9C9C5)
            : Color(hex: 0x293D3D)
        let matchingBlocks = previewMatchingBlocks
        let activeBlockIndex = matchingBlocks.indices
            .contains(activePreviewMatch)
            ? matchingBlocks[activePreviewMatch]
            : nil

        return VStack(spacing: 0) {
            PaneHeader(
                eyebrow: "PREVIEW",
                title: "미리보기",
                dark: nightPreview
            )

            if previewSearchVisible {
                previewSearchBar
            }

            NativeVerticalScrollView(
                knobStyle: nightPreview ? .light : .dark,
                scrollProgress: previewScrollBinding
            ) {
                LazyVStack(alignment: .leading, spacing: 18) {
                    ForEach(
                        Array(previewBlocks.enumerated()),
                        id: \.offset
                    ) { blockIndex, block in
                        PreviewBlock(
                            block: block,
                            night: nightPreview,
                            searchQuery: renderedPreviewSearchQuery,
                            searchActive: blockIndex == activeBlockIndex
                        )
                    }
                }
                .frame(
                    maxWidth: previewOnly ? 920 : .infinity,
                    alignment: .leading
                )
                .frame(maxWidth: .infinity)
                .padding(.horizontal, 58)
                .padding(.vertical, 44)
            }
            .background(background)

            HStack {
                Text("읽는 시간 약 \(readingMinutes)분")
                Spacer()
                Text("마지막 변경이 바로 반영됩니다")
            }
            .font(.system(size: 10))
            .foregroundStyle(foreground.opacity(0.55))
            .padding(.horizontal, 24)
            .frame(height: 38)
            .background(
                nightPreview
                    ? Color(hex: 0x132B2C)
                    : Color(hex: 0xEEEEE7)
            )
        }
        .background(background)
    }

    private var previewSearchBar: some View {
        let matchingBlocks = previewMatchingBlocks

        return HStack(spacing: 8) {
            Image(systemName: "magnifyingglass")
                .foregroundStyle(
                    nightPreview ? Color.white.opacity(0.55) : Color.black.opacity(0.5)
                )
            TextField("미리보기에서 찾기", text: $previewSearchQuery)
                .textFieldStyle(.plain)
                .focused($previewSearchFocused)
                .onSubmit {
                    movePreviewMatch(by: 1)
                }
            Text(
                matchingBlocks.isEmpty
                    ? "결과 없음"
                    : "\(activePreviewMatch + 1)/\(matchingBlocks.count)"
            )
            .font(.system(size: 11, design: .monospaced))
            .foregroundStyle(
                nightPreview ? Color.white.opacity(0.55) : Color.black.opacity(0.5)
            )
            Button {
                movePreviewMatch(by: -1)
            } label: {
                Image(systemName: "chevron.up")
            }
            .buttonStyle(.plain)
            .disabled(matchingBlocks.isEmpty)
            Button {
                movePreviewMatch(by: 1)
            } label: {
                Image(systemName: "chevron.down")
            }
            .buttonStyle(.plain)
            .disabled(matchingBlocks.isEmpty)
            Button {
                closePreviewSearch()
            } label: {
                Image(systemName: "xmark")
            }
            .buttonStyle(.plain)
        }
        .padding(.horizontal, 16)
        .frame(height: 42)
        .background(
            nightPreview
                ? Color(hex: 0x193334)
                : Color(hex: 0xEEEEE7)
        )
        .onExitCommand {
            closePreviewSearch()
        }
    }
}

struct PaneHeader: View {
    let eyebrow: String
    let title: String
    let dark: Bool

    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 4) {
                Text(eyebrow)
                    .font(.system(size: 8, weight: .bold, design: .monospaced))
                    .tracking(1.4)
                    .foregroundStyle(
                        dark ? Color(hex: 0x6F8E8A) : .gray
                    )
                Text(title)
                    .font(.system(size: 15, weight: .bold))
                    .foregroundStyle(
                        dark ? .white : Color(hex: 0x183132)
                    )
            }
            Spacer()
            if title == "미리보기" {
                HStack(spacing: 6) {
                    Circle()
                        .fill(Color(hex: 0x27AD85))
                        .frame(width: 6, height: 6)
                    Text("실시간")
                }
                .font(.system(size: 10, weight: .medium))
                .foregroundStyle(Color(hex: 0x27AD85))
            }
        }
        .padding(.horizontal, 28)
        .frame(height: 66)
        .background(
            dark ? Color(hex: 0x172F30) : Color(hex: 0xF7F6F0)
        )
        .overlay(alignment: .bottom) {
            Rectangle()
                .fill(dark ? .white.opacity(0.08) : .black.opacity(0.09))
                .frame(height: 1)
        }
    }
}

struct PreviewBlock: View {
    let block: MarkdownBlock
    let night: Bool
    let searchQuery: String
    let searchActive: Bool

    private var ink: Color {
        night ? Color(hex: 0xB9C9C5) : Color(hex: 0x293D3D)
    }

    private var strongInk: Color {
        night ? Color(hex: 0xEDF4F1) : Color(hex: 0x183132)
    }

    var body: some View {
        Group {
            switch block.kind {
        case let .heading(level):
            VStack(alignment: .leading, spacing: 14) {
                Text(
                    highlightedMarkdown(
                        block.text,
                        query: searchQuery,
                        night: night
                    )
                )
                    .font(
                        .system(
                            size: level == 1 ? 34 : level == 2 ? 23 : 18,
                            weight: .bold
                        )
                    )
                    .foregroundStyle(strongInk)
                if level == 1 {
                    RoundedRectangle(cornerRadius: 2)
                        .fill(Color(hex: 0xFF6947))
                        .frame(width: 38, height: 3)
                }
            }
            .padding(.top, level == 1 ? 0 : 12)

        case .paragraph:
            Text(
                highlightedMarkdown(
                    block.text,
                    query: searchQuery,
                    night: night
                )
            )
                .font(.system(size: 14))
                .lineSpacing(7)
                .foregroundStyle(ink)
                .textSelection(.enabled)

        case .quote:
            Text(
                highlightedMarkdown(
                    block.text,
                    query: searchQuery,
                    night: night
                )
            )
                .font(.system(size: 14).italic())
                .lineSpacing(6)
                .foregroundStyle(ink.opacity(0.78))
                .padding(.vertical, 14)
                .padding(.horizontal, 18)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(
                    night
                        ? Color(hex: 0x193334)
                        : Color(hex: 0xEEEEE7)
                )
                .overlay(alignment: .leading) {
                    Rectangle()
                        .fill(Color(hex: 0xFF6947))
                        .frame(width: 3)
                }

        case let .code(language):
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Circle()
                        .fill(Color(hex: 0xFF6947))
                        .frame(width: 7, height: 7)
                    Circle()
                        .fill(Color(hex: 0xE6B94A))
                        .frame(width: 7, height: 7)
                    Circle()
                        .fill(Color(hex: 0x27AD85))
                        .frame(width: 7, height: 7)
                    Spacer()
                    Text(language.uppercased())
                        .font(
                            .system(
                                size: 9,
                                weight: .semibold,
                                design: .monospaced
                            )
                        )
                        .foregroundStyle(.white.opacity(0.42))
                }
                ScrollView(.horizontal) {
                    Text(
                        highlightedMarkdown(
                            block.text,
                            query: searchQuery,
                            night: true
                        )
                    )
                        .font(.system(size: 12, design: .monospaced))
                        .foregroundStyle(Color(hex: 0xD9E6E2))
                        .textSelection(.enabled)
                }
            }
            .padding(18)
            .background(Color(hex: 0x132C2D))
            .clipShape(RoundedRectangle(cornerRadius: 10))

        case let .list(marker):
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Text(marker)
                    .foregroundStyle(Color(hex: 0xFF6947))
                Text(
                    highlightedMarkdown(
                        block.text,
                        query: searchQuery,
                        night: night
                    )
                )
                    .foregroundStyle(ink)
            }
            .font(.system(size: 14))

        case let .task(checked):
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Image(
                    systemName: checked
                        ? "checkmark.square.fill"
                        : "square"
                )
                .foregroundStyle(
                    checked ? Color(hex: 0x27AD85) : ink.opacity(0.5)
                )
                Text(
                    highlightedMarkdown(
                        block.text,
                        query: searchQuery,
                        night: night
                    )
                )
                    .foregroundStyle(ink)
            }
            .font(.system(size: 14))

        case .table:
            ScrollView(.horizontal) {
                Text(
                    highlightedMarkdown(
                        block.text,
                        query: searchQuery,
                        night: night
                    )
                )
                    .font(.system(size: 12, design: .monospaced))
                    .foregroundStyle(ink)
                    .textSelection(.enabled)
                    .padding(16)
            }
            .background(
                night ? Color(hex: 0x193334) : Color(hex: 0xEEEEE7)
            )
            .clipShape(RoundedRectangle(cornerRadius: 9))

        case .rule:
            Rectangle()
                .fill(ink.opacity(0.18))
                .frame(height: 1)
                .padding(.vertical, 12)
            }
        }
        .background {
            SearchMatchAnchor(active: searchActive)
        }
    }
}

struct MarkviewToolbarButtonStyle: ButtonStyle {
    var primary = false

    /// 마크뷰 상단 바에 맞는 네이티브 버튼 모양을 만듭니다.
    /// primary가 참이면 코랄색 저장 버튼으로 강조합니다.
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 12, weight: .semibold))
            .foregroundStyle(.white)
            .padding(.horizontal, 14)
            .frame(height: 36)
            .background(
                primary
                    ? Color(hex: 0xFF6947)
                    : .white.opacity(configuration.isPressed ? 0.13 : 0.08)
            )
            .clipShape(RoundedRectangle(cornerRadius: 8))
            .scaleEffect(configuration.isPressed ? 0.98 : 1)
    }
}

extension Color {
    /// 16진수 RGB 정수로 SwiftUI 색상을 생성합니다.
    /// 웹 시안과 같은 브랜드 색상을 네이티브 화면에서 재사용합니다.
    init(hex: UInt32) {
        self.init(
            .sRGB,
            red: Double((hex >> 16) & 0xFF) / 255,
            green: Double((hex >> 8) & 0xFF) / 255,
            blue: Double(hex & 0xFF) / 255,
            opacity: 1
        )
    }
}
