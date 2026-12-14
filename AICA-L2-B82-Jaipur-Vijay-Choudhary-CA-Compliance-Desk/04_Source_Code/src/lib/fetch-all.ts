const PAGE = 1000;

type Result = PromiseLike<{ data: unknown[] | null; error: { message: string } | null }>;

/**
 * Supabase returns at most 1000 rows per request. The query must have a stable
 * order.
 */
export async function fetchAll<T>(page: (from: number, to: number) => Result): Promise<T[]> {
  const rows: T[] = [];
  for (let from = 0; ; from += PAGE) {
    const { data, error } = await page(from, from + PAGE - 1);
    if (error) throw new Error(error.message);
    rows.push(...((data ?? []) as T[]));
    if (!data || data.length < PAGE) return rows;
  }
}
