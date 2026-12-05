import "server-only";

import { getSupabaseServerClient } from "@/lib/supabase/server";

import type { Row, TableName, TableSource } from "./tools";

const PAGE = 1000;

export class DataError extends Error {}

/**
 * Reads whole tables from Supabase with select only, a page at a time, and
 * keeps them for the rest of one chat request (several tool calls often read
 * the same table). Nothing here writes.
 */
export function supabaseTables(): TableSource {
  const db = getSupabaseServerClient();
  const cache = new Map<TableName, Promise<Row[]>>();

  async function load(name: TableName): Promise<Row[]> {
    const rows: Row[] = [];
    for (let from = 0; ; from += PAGE) {
      const res = await db.from(name).select("*").range(from, from + PAGE - 1);
      if (res.error) {
        // A table from an optional migration that has not been run yet reads as empty.
        if (res.error.code === "PGRST205" || res.error.code === "42P01") return [];
        throw new DataError(`Could not read ${name} from Supabase.`);
      }
      rows.push(...((res.data ?? []) as Row[]));
      if ((res.data ?? []).length < PAGE) return rows;
    }
  }

  return {
    table(name) {
      let p = cache.get(name);
      if (!p) {
        p = load(name);
        cache.set(name, p);
        p.catch(() => cache.delete(name));
      }
      return p;
    },
  };
}
