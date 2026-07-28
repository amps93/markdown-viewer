/**
 * Cloudflare Worker에서 정적 자산을 읽는 바인딩의 최소 타입입니다.
 * 로컬 타입 검사에서 배포 런타임의 ASSETS.fetch 사용법을 확인할 때 사용합니다.
 */
interface Fetcher {
  fetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response>;
}

/**
 * 마크뷰가 필요할 때 연결할 수 있는 D1 데이터베이스 바인딩 타입입니다.
 * 현재 앱은 데이터베이스를 사용하지 않지만 기본 배포 골격의 타입을 보존합니다.
 */
interface D1Database {
  prepare(query: string): unknown;
}

declare module "cloudflare:workers" {
  export const env: {
    DB?: D1Database;
  };
}
