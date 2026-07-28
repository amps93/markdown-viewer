import { env } from "cloudflare:workers";
import { drizzle } from "drizzle-orm/d1";
import * as schema from "./schema";

/**
 * Cloudflare D1 바인딩으로 Drizzle 데이터베이스 클라이언트를 생성합니다.
 * 데이터베이스 기능을 추가한 뒤 DB 바인딩이 준비된 환경에서 호출합니다.
 */
export function getDb() {
  if (!env.DB) {
    throw new Error(
      "Cloudflare D1 binding `DB` is unavailable. Set the `d1` field in .openai/hosting.json to `DB` or let your control plane inject the real binding values before using the database."
    );
  }

  return drizzle(env.DB, { schema });
}
