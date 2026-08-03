#!/usr/bin/env python3
"""마크뷰 Windows 실행 파일과 설치 프로그램을 생성합니다."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional


def project_paths() -> dict[str, Path]:
    """Windows 빌드에 필요한 프로젝트 경로를 이름별로 반환합니다.

    모든 빌드 함수가 동일한 절대 경로를 사용하도록 소스, 아이콘,
    버전 정보, 설치 스크립트와 출력 폴더를 한곳에서 정의합니다.
    """

    root = Path(__file__).resolve().parent.parent
    return {
        "root": root,
        "source": root / "desktop" / "windows" / "markview_windows.py",
        "icon": root / "desktop" / "windows" / "assets" / "Markview.ico",
        "logo": root / "desktop" / "windows" / "assets" / "Markview.png",
        "version": root / "desktop" / "windows" / "version_info.txt",
        "installer": root / "desktop" / "windows" / "installer.iss",
        "release": root / "release" / "windows",
        "work": root / "build" / "windows",
    }


def run_source_test(paths: dict[str, Path]) -> None:
    """GUI를 열지 않고 Windows 앱의 마크다운 핵심 기능을 검사합니다.

    현재 Python으로 소스의 자체 검사를 실행하므로 macOS와 CI에서도
    파서 오류를 실행 파일 패키징 전에 발견할 수 있습니다.
    """

    subprocess.run(
        [sys.executable, str(paths["source"]), "--self-test"],
        check=True,
    )


def validate_configuration(paths: dict[str, Path]) -> None:
    """Windows 패키징에 필요한 파일과 설치 설정의 연결을 검증합니다.

    누락된 파일, 잘못된 파일 연결 확장자 또는 실행 파일 참조를 확인해
    Windows 빌드 머신에 가기 전에 구성 오류를 알려줍니다.
    """

    required = ("source", "icon", "logo", "version", "installer")
    missing = [str(paths[name]) for name in required if not paths[name].exists()]
    if missing:
        raise FileNotFoundError("필수 Windows 빌드 파일 누락:\n" + "\n".join(missing))

    installer_text = paths["installer"].read_text(encoding="utf-8-sig")
    required_fragments = (
        "Markview.exe",
        "Software\\Classes\\.md",
        "Software\\Classes\\.markdown",
        "Markview.Markdown",
    )
    absent = [
        fragment
        for fragment in required_fragments
        if fragment not in installer_text
    ]
    if absent:
        raise ValueError("Windows 설치 설정 누락: " + ", ".join(absent))


def find_inno_setup() -> Optional[Path]:
    """Windows에서 Inno Setup 컴파일러 실행 파일을 찾습니다.

    PATH를 먼저 확인하고 일반적인 64비트·32비트 설치 위치를 차례로
    검사하며, 발견하지 못하면 None을 반환합니다.
    """

    from_path = shutil.which("ISCC.exe") or shutil.which("iscc")
    if from_path:
        return Path(from_path)

    candidates = []
    for variable in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(variable)
        if base:
            candidates.append(Path(base) / "Inno Setup 6" / "ISCC.exe")
    return next((candidate for candidate in candidates if candidate.exists()), None)


def build_executable(paths: dict[str, Path]) -> Path:
    """PyInstaller로 의존성이 포함된 폴더형 Windows 앱을 만듭니다.

    사용자의 PC에 Python이 없어도 실행되며, one-file 자동 압축 해제를
    피해서 백신의 휴리스틱 오탐 가능성을 줄이고 시작 속도도 개선합니다.
    """

    release = paths["release"]
    work = paths["work"]
    release.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    icon_data = f"{paths['icon']}{os.pathsep}assets"
    logo_data = f"{paths['logo']}{os.pathsep}assets"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onedir",
            "--windowed",
            "--name",
            "Markview",
            "--icon",
            str(paths["icon"]),
            "--version-file",
            str(paths["version"]),
            "--add-data",
            icon_data,
            "--add-data",
            logo_data,
            "--distpath",
            str(release),
            "--workpath",
            str(work / "pyinstaller"),
            "--specpath",
            str(work),
            str(paths["source"]),
        ],
        check=True,
        cwd=paths["root"],
    )
    executable = release / "Markview" / "Markview.exe"
    if not executable.exists():
        raise FileNotFoundError(f"Windows 실행 파일 생성 실패: {executable}")
    return executable


def package_portable(paths: dict[str, Path], executable: Path) -> Path:
    """폴더형 Windows 앱을 압축한 휴대용 ZIP 파일을 생성합니다.

    설치 프로그램을 사용하지 않을 때도 전체 런타임 폴더를 빠짐없이
    내려받아 실행할 수 있도록 Markview 폴더 전체를 ZIP으로 묶습니다.
    """

    application_dir = executable.parent
    destination = paths["release"] / "Markview-Windows-Portable.zip"
    if destination.exists():
        destination.unlink()
    archive = shutil.make_archive(
        str(destination.with_suffix("")),
        "zip",
        root_dir=application_dir.parent,
        base_dir=application_dir.name,
    )
    return Path(archive)


def build_installer(paths: dict[str, Path], executable: Path) -> Path:
    """Inno Setup으로 설치·제거와 파일 연결을 지원하는 설치 파일을 만듭니다.

    생성된 설치 프로그램은 사용자별 Programs 폴더에 앱을 복사하고
    `.md`와 `.markdown`을 마크뷰로 열 수 있도록 등록합니다.
    """

    if not executable.exists():
        raise FileNotFoundError(f"설치할 실행 파일이 없습니다: {executable}")
    compiler = find_inno_setup()
    if compiler is None:
        raise FileNotFoundError(
            "Inno Setup 6을 찾지 못했습니다. "
            "winget install JRSoftware.InnoSetup 후 다시 실행하세요."
        )
    subprocess.run(
        [str(compiler), str(paths["installer"])],
        check=True,
        cwd=paths["root"],
    )
    installer = paths["release"] / "마크뷰-Windows-Setup.exe"
    if not installer.exists():
        raise FileNotFoundError(f"Windows 설치 파일 생성 실패: {installer}")
    return installer


def main() -> int:
    """명령행 옵션에 따라 Windows 구성 검사 또는 전체 패키징을 실행합니다."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Windows 빌드 없이 소스와 설치 구성을 검사합니다.",
    )
    parser.add_argument(
        "--skip-installer",
        action="store_true",
        help="Markview.exe만 만들고 Inno Setup 단계를 건너뜁니다.",
    )
    args = parser.parse_args()
    paths = project_paths()
    validate_configuration(paths)
    run_source_test(paths)
    if args.check:
        print("Windows 빌드 구성 검사 통과")
        return 0
    if sys.platform != "win32":
        parser.error("Windows 실행 파일은 Windows 환경에서만 빌드할 수 있습니다.")

    executable = build_executable(paths)
    portable = package_portable(paths, executable)
    print(executable)
    print(portable)
    if not args.skip_installer:
        build_installer(paths, executable)
        print("Windows installer build completed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
