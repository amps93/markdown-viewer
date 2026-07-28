# 마크뷰

인터넷 연결 없이 실행되는 macOS용 마크다운 편집기입니다. 왼쪽에서
마크다운을 작성하면 오른쪽에 완성된 문서가 실시간으로 표시됩니다.

## 데스크톱 앱 실행

`release/마크뷰.app`을 Finder에서 더블클릭합니다.

개발 중 바로 실행하려면:

```bash
python3 scripts/build_macos_app.py
open release/마크뷰.app
```

`.md`나 `.markdown` 파일을 Finder에서 더블클릭하면 마크뷰로 바로
열립니다.

## 주요 기능

- 마크다운 작성과 실시간 미리보기
- `미리보기만` 버튼 또는 `Command+2`로 작성 영역 숨기기
- `.md`, `.markdown`, `.txt` 파일 열기와 저장
- 제목, 목록, 체크박스, 인용문, 표, 코드 블록 지원
- 종이색·야간색 미리보기 테마
- macOS 표준 키보드 단축키
- 외부 패키지가 필요 없는 네이티브 SwiftUI 오프라인 실행

## 자체 검사

`scripts/build_macos_app.py`가 Swift 컴파일, 앱 번들 생성, 코드 서명을
한 번에 수행합니다.

기존 웹 버전 코드는 `app/`에 남아 있지만, 기본 결과물은
`release/마크뷰.app` 데스크톱 앱입니다.
