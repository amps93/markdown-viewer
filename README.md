# 마크뷰

인터넷 연결 없이 실행되는 macOS·Windows용 마크다운 편집기입니다.
각 운영체제에 맞는 별도 데스크톱 앱으로 제공하며, 왼쪽에서 작성한
마크다운을 오른쪽에서 실시간으로 확인할 수 있습니다.

## 설치

### macOS

지원 환경은 macOS 13 이상이며 Apple Silicon과 Intel Mac을 모두
지원합니다.

1. `release/마크뷰-macOS.dmg`를 엽니다.
2. 마크뷰를 DMG 안의 `Applications` 폴더로 드래그합니다.
3. 설치한 마크뷰를 실행합니다.

개발자 서명·공증 인증서가 없는 개인 빌드에서는 최초 실행 시 Finder에서
앱을 우클릭한 뒤 `열기`를 선택해야 할 수 있습니다.

### Windows

지원 환경은 64비트 Windows 10·11입니다.

1. GitHub Actions의 `Build desktop installers` 작업을 실행합니다.
2. 완료된 `markview-windows` 결과물을 내려받습니다.
3. `마크뷰-Windows-Setup.exe`를 실행합니다.

설치 프로그램은 관리자 권한 없이 사용자 Programs 폴더에 앱을 설치하고,
시작 메뉴·선택적 바탕 화면 바로가기와 `.md`, `.markdown` 파일 연결을
등록합니다. 코드 서명 인증서가 없는 빌드는 Windows SmartScreen에서
`추가 정보` → `실행` 확인이 필요할 수 있습니다.

## 주요 기능

- 마크다운 작성과 실시간 미리보기
- `미리보기만` 버튼 또는 `Command+2`·`Ctrl+2`로 작성 영역 숨기기
- `.md`, `.markdown`, `.txt` 파일 열기와 저장
- 제목, 목록, 체크박스, 인용문, 표, 코드 블록 지원
- 종이색·야간색 미리보기 테마
- 운영체제별 표준 키보드 단축키
- 설치 후 외부 패키지 없이 오프라인 실행

macOS에서는 `Command`, Windows에서는 `Ctrl` 키를 사용합니다.

## 프로젝트 구조

```text
desktop/
  macos/MarkviewApp.swift
  windows/markview_windows.py
  windows/installer.iss
scripts/
  build_macos_app.py
  build_windows_app.py
```

macOS는 SwiftUI·AppKit 네이티브 앱이고 Windows는 Python·Tk를
PyInstaller로 단일 실행 파일에 패키징한 앱입니다. 문서 형식과 주요
기능은 같지만 UI 구현과 설치 방식은 운영체제별로 분리되어 있습니다.

## 로컬 빌드

macOS에서 앱, ZIP, DMG 만들기:

```bash
python3 scripts/build_macos_app.py
```

Windows에서 실행 파일과 설치 프로그램 만들기:

```powershell
py -3 -m pip install pyinstaller==6.16.0
winget install JRSoftware.InnoSetup
py -3 scripts\build_windows_app.py
```

Windows 결과물은 `release\windows`에 생성됩니다.

## 자동 빌드

`.github/workflows/build-desktop.yml`은 다음 결과물을 별도 운영체제에서
생성하고 설치까지 검사합니다.

- macOS: `마크뷰-macOS.dmg`, `마크뷰-macOS.zip`
- Windows: `마크뷰-Windows-Setup.exe`, `Markview.exe`

Git 태그를 `v2.2.0`과 같은 형식으로 푸시하면 두 운영체제 설치 파일을
포함한 GitHub Release도 자동 생성됩니다.

## 자체 검사

Windows 소스와 설치 구성을 현재 운영체제에서 검사하려면:

```bash
python3 scripts/build_windows_app.py --check
```

기존 웹 버전 코드는 `app/`에 남아 있지만, 기본 결과물은
플랫폼별 데스크톱 설치 파일입니다.
