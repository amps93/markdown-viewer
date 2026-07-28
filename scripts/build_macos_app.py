#!/usr/bin/env python3
"""마크뷰 Python 소스를 더블클릭 가능한 macOS 앱 번들로 패키징합니다."""

from __future__ import annotations

import os
import plistlib
import shutil
from pathlib import Path


def build_app() -> Path:
    """desktop/markview.py를 release/마크뷰.app 구조로 복사합니다.

    기존 release 앱 번들은 빌드 산출물로 간주해 교체하며, 아이콘 파일이
    준비된 경우 앱 리소스와 Info.plist에 자동으로 포함합니다.
    """

    root = Path(__file__).resolve().parent.parent
    source = root / "desktop" / "markview.py"
    icon = root / "desktop" / "assets" / "Markview.icns"
    bundle = root / "release" / "마크뷰.app"
    contents = bundle / "Contents"
    macos = contents / "MacOS"
    resources = contents / "Resources"

    if bundle.exists():
        shutil.rmtree(bundle)
    macos.mkdir(parents=True)
    resources.mkdir(parents=True)

    shutil.copy2(source, resources / "markview.py")
    if icon.exists():
        shutil.copy2(icon, resources / "Markview.icns")

    launcher = """#!/bin/sh
APP_DIR="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
exec /usr/bin/python3 "$APP_DIR/Resources/markview.py" "$@"
"""
    launcher_path = macos / "Markview"
    launcher_path.write_text(launcher, encoding="utf-8")
    os.chmod(launcher_path, 0o755)

    info = {
        "CFBundleDevelopmentRegion": "ko",
        "CFBundleDisplayName": "마크뷰",
        "CFBundleExecutable": "Markview",
        "CFBundleIdentifier": "com.markview.desktop",
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": "마크뷰",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.0.1",
        "CFBundleVersion": "2",
        "LSMinimumSystemVersion": "11.0",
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
    return bundle


def main() -> int:
    """macOS 앱 번들을 만든 뒤 완성된 경로를 출력합니다."""

    bundle = build_app()
    print(bundle)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
