#!/usr/bin/env python3
"""마크뷰 SwiftUI 소스를 설치 가능한 macOS 배포 파일로 패키징합니다."""

from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import tempfile
from pathlib import Path

APP_VERSION = "2.2.11"
BUILD_VERSION = "17"


def compile_architecture(source: Path, output: Path, architecture: str) -> None:
    """지정한 macOS CPU 아키텍처용 SwiftUI 실행 파일을 컴파일합니다.

    아키텍처별 모듈 캐시를 분리해 Apple Silicon과 Intel 빌드를
    안전하게 병렬 또는 연속 생성할 수 있습니다.
    """

    module_cache = Path(f"/tmp/markview-swift-module-cache-{architecture}")
    module_cache.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "xcrun",
            "swiftc",
            "-parse-as-library",
            "-enable-bare-slash-regex",
            "-O",
            "-target",
            f"{architecture}-apple-macos13.0",
            "-module-cache-path",
            str(module_cache),
            str(source),
            "-o",
            str(output),
            "-framework",
            "SwiftUI",
            "-framework",
            "AppKit",
        ],
        check=True,
    )


def build_app() -> Path:
    """네이티브 SwiftUI 소스를 release/마크뷰.app으로 컴파일합니다.

    기존 release 앱 번들은 빌드 산출물로 간주해 교체하며, 아이콘 파일이
    준비된 경우 앱 리소스와 Info.plist에 자동으로 포함합니다.
    """

    root = Path(__file__).resolve().parent.parent
    source = root / "desktop" / "macos" / "MarkviewApp.swift"
    icon = root / "desktop" / "assets" / "Markview.icns"
    bundle = root / "release" / "마크뷰.app"
    contents = bundle / "Contents"
    macos = contents / "MacOS"
    resources = contents / "Resources"

    if bundle.exists():
        shutil.rmtree(bundle)
    macos.mkdir(parents=True)
    resources.mkdir(parents=True)

    if icon.exists():
        shutil.copy2(icon, resources / "Markview.icns")

    launcher_path = macos / "Markview"
    binary_staging = Path(tempfile.mkdtemp(prefix="markview-binaries-"))
    try:
        architecture_binaries = []
        for architecture in ("arm64", "x86_64"):
            architecture_binary = binary_staging / f"Markview-{architecture}"
            compile_architecture(source, architecture_binary, architecture)
            architecture_binaries.append(architecture_binary)
        subprocess.run(
            [
                "lipo",
                "-create",
                *[str(binary) for binary in architecture_binaries],
                "-output",
                str(launcher_path),
            ],
            check=True,
        )
    finally:
        shutil.rmtree(binary_staging, ignore_errors=True)
    os.chmod(launcher_path, 0o755)

    info = {
        "CFBundleDevelopmentRegion": "ko",
        "CFBundleDisplayName": "마크뷰",
        "CFBundleExecutable": "Markview",
        "CFBundleIdentifier": "com.markview.desktop",
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": "마크뷰",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": APP_VERSION,
        "CFBundleVersion": BUILD_VERSION,
        "LSMinimumSystemVersion": "13.0",
        "NSHighResolutionCapable": True,
        "CFBundleDocumentTypes": [
            {
                "CFBundleTypeExtensions": ["md", "markdown"],
                "LSItemContentTypes": ["net.daringfireball.markdown"],
                "CFBundleTypeName": "Markdown Document",
                "CFBundleTypeRole": "Editor",
                "LSHandlerRank": "Owner",
            },
            {
                "CFBundleTypeExtensions": ["txt"],
                "LSItemContentTypes": ["public.plain-text"],
                "CFBundleTypeName": "Plain Text Document",
                "CFBundleTypeRole": "Editor",
                "LSHandlerRank": "Alternate",
            }
        ],
        "LSSupportsOpeningDocumentsInPlace": True,
        "LSMultipleInstancesProhibited": True,
        "UTExportedTypeDeclarations": [
            {
                "UTTypeConformsTo": ["public.plain-text"],
                "UTTypeDescription": "Markdown Document",
                "UTTypeIdentifier": "net.daringfireball.markdown",
                "UTTypeTagSpecification": {
                    "public.filename-extension": ["md", "markdown"],
                    "public.mime-type": ["text/markdown"],
                },
            }
        ],
    }
    if icon.exists():
        info["CFBundleIconFile"] = "Markview"

    with (contents / "Info.plist").open("wb") as plist_file:
        plistlib.dump(info, plist_file, sort_keys=False)
    (contents / "PkgInfo").write_text("APPL????", encoding="ascii")
    signing_identity = os.environ.get("MARKVIEW_CODESIGN_IDENTITY", "-")
    sign_command = [
        "codesign",
        "--force",
        "--deep",
        "--sign",
        signing_identity,
    ]
    if signing_identity != "-":
        sign_command.extend(["--options", "runtime", "--timestamp"])
    sign_command.append(str(bundle))
    subprocess.run(sign_command, check=True)
    return bundle


def package_zip(bundle: Path) -> Path:
    """완성된 앱 번들을 배포용 ZIP 파일로 압축합니다.

    기존 ZIP은 임시 파일을 정상 생성한 뒤 교체해 중간 실패 시에도
    이전 배포 파일이 손상되지 않게 합니다.
    """

    destination = bundle.parent / "마크뷰-macOS.zip"
    temporary = bundle.parent / ".마크뷰-macOS.zip"
    if temporary.exists():
        temporary.unlink()
    subprocess.run(
        [
            "ditto",
            "-c",
            "-k",
            "--sequesterRsrc",
            "--keepParent",
            str(bundle),
            str(temporary),
        ],
        check=True,
    )
    temporary.replace(destination)
    return destination


def package_dmg(bundle: Path) -> Path:
    """앱과 Applications 바로가기가 들어 있는 설치용 DMG를 만듭니다.

    사용자는 DMG를 연 뒤 마크뷰를 Applications 폴더로 드래그해
    일반적인 macOS 앱과 같은 방식으로 설치할 수 있습니다.
    """

    destination = bundle.parent / "마크뷰-macOS.dmg"
    temporary = bundle.parent / ".마크뷰-macOS.dmg"
    staging = Path(tempfile.mkdtemp(prefix="markview-dmg-"))
    try:
        shutil.copytree(bundle, staging / bundle.name)
        (staging / "Applications").symlink_to("/Applications")
        if temporary.exists():
            temporary.unlink()
        subprocess.run(
            [
                "hdiutil",
                "create",
                "-volname",
                "마크뷰",
                "-srcfolder",
                str(staging),
                "-ov",
                "-format",
                "UDZO",
                str(temporary),
            ],
            check=True,
        )
        temporary.replace(destination)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return destination


def main() -> int:
    """macOS 앱과 ZIP·DMG 설치 파일을 만든 뒤 경로를 출력합니다."""

    bundle = build_app()
    archive = package_zip(bundle)
    disk_image = package_dmg(bundle)
    print(bundle)
    print(archive)
    print(disk_image)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
