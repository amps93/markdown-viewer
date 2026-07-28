import type { Metadata } from "next";
import { headers } from "next/headers";
import "./globals.css";

/**
 * 현재 접속 주소를 기준으로 검색·공유용 메타데이터를 생성합니다.
 * 배포 주소가 달라져도 올바른 대표 이미지 절대 경로를 만들기 위해 사용합니다.
 */
export async function generateMetadata(): Promise<Metadata> {
  const incomingHeaders = await headers();
  const host = incomingHeaders.get("host") ?? "localhost:3000";
  const protocol =
    incomingHeaders.get("x-forwarded-proto") ??
    (host.includes("localhost") ? "http" : "https");
  const origin = `${protocol}://${host}`;
  const title = "마크뷰 — 생각을 쓰면, 바로 문서가 됩니다";
  const description =
    "브라우저에서 바로 쓰고 확인하는 빠르고 아름다운 마크다운 편집기";

  return {
    metadataBase: new URL(origin),
    title,
    description,
    openGraph: {
      title,
      description,
      type: "website",
      url: origin,
      images: [
        {
          url: `${origin}/og.png`,
          width: 1200,
          height: 630,
          alt: "마크뷰 마크다운 편집기",
        },
      ],
    },
    twitter: {
      card: "summary_large_image",
      title,
      description,
      images: [`${origin}/og.png`],
    },
  };
}

/**
 * 마크뷰 전체 페이지의 언어와 공통 레이아웃을 설정합니다.
 * 모든 화면은 이 레이아웃 안에서 렌더링됩니다.
 */
export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
