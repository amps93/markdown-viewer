import CoreServices
import Foundation
import UniformTypeIdentifiers

/// 파일 확장자에 대응하는 UTI를 찾고 마크뷰를 기본 편집기로 설정합니다.
/// 앱 번들을 LaunchServices에 등록한 뒤 md와 markdown 확장자에 사용합니다.
func setMarkviewAsDefault(for extensionName: String) throws {
    guard let contentTypeIdentifier = UTType(
        filenameExtension: extensionName,
        conformingTo: .plainText
    )?.identifier else {
        throw NSError(
            domain: "MarkviewDefaultApp",
            code: 1,
            userInfo: [
                NSLocalizedDescriptionKey:
                    "\(extensionName) 확장자의 문서 형식을 확인할 수 없습니다."
            ]
        )
    }

    let result = LSSetDefaultRoleHandlerForContentType(
        contentTypeIdentifier as CFString,
        .all,
        "com.markview.desktop" as CFString
    )
    guard result == noErr else {
        throw NSError(
            domain: NSOSStatusErrorDomain,
            code: Int(result),
            userInfo: [
                NSLocalizedDescriptionKey:
                    "\(extensionName) 기본 앱을 설정하지 못했습니다."
            ]
        )
    }
}

/// 마크다운 확장자 두 종류를 마크뷰에 연결하고 결과를 출력합니다.
/// 스크립트를 직접 실행하면 md와 markdown 파일의 기본 앱이 변경됩니다.
func main() throws {
    try setMarkviewAsDefault(for: "md")
    try setMarkviewAsDefault(for: "markdown")
    print("마크뷰를 .md와 .markdown 파일의 기본 앱으로 설정했습니다.")
}

do {
    try main()
} catch {
    fputs("기본 앱 설정 실패: \(error.localizedDescription)\n", stderr)
    exit(1)
}
