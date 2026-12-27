export type Control = (op: string, arg?: unknown) => Promise<unknown>

export interface InventoryFixture {
  movementCount: number
  movementIds: number[]
  discrepancyCount: number
}

/**
 * Disposable fixture: 61 stock movements (IDs 1..61), three discrepancies,
 * and one duty row. Uses the isolated e2e backend only; never operational DB.
 */
export async function seedInventoryFixture(control: Control): Promise<InventoryFixture> {
  await control('initial-fixture')
  await control('db-query', { sql: 'delete from stock_movement' })
  await control('db-query', {
    sql: "insert into duty(id,user,slot,sys_open,phys_open,float_cash) values(42,'e2e.owner','Pagi',152,152,150000)",
  })
  await control('db-query', {
    sql: `
      WITH RECURSIVE nums(n) AS (
        SELECT 1
        UNION ALL
        SELECT n + 1 FROM nums WHERE n < 61
      )
      INSERT INTO stock_movement(
        id, branch_id, catalog_id, type, quantity, time, actor, reference_id, reason
      )
      SELECT
        n,
        'PLAJU',
        CASE WHEN n % 7 = 0 THEN 1 WHEN n % 11 = 0 THEN 2 ELSE 5 END,
        CASE WHEN n % 3 = 0 THEN 'keluar' ELSE 'masuk' END,
        1 + (n % 9),
        strftime('%Y-%m-%d %H:%M:%S', '2026-12-20 00:00:00', '+' || (n - 1) || ' hours'),
        'fixture',
        'P2C-' || printf('%03d', n),
        'Uji pagination mutasi ' || n
      FROM nums
    `,
  })
  await control('db-query', {
    sql: `
      INSERT INTO stock_discrepancy(
        id, duty_id, sys_stock_at_audit, phys_stock_at_audit, diff, reason,
        reporter, reported_at, check_status, catalog_id,
        anchor_physical, anchor_book_stock, case_version
      )
      VALUES
        (1, 42, 100, 98, -2, 'Uji selisih 1', 'e2e.owner', '2026-12-20 10:00:00', 'pending', 5, 98, 100, 1),
        (2, 42, 200, 205, 5, 'Uji selisih 2', 'e2e.kasir', '2026-12-20 11:00:00', 'pending', 1, 205, 200, 1),
        (3, 42, 300, 290, -10, 'Uji selisih 3', 'e2e.owner', '2026-12-20 12:00:00', 'recount_required', 2, 290, 300, 1)
    `,
  })

  const rows = (await control('db-query', {
    sql: 'select id from stock_movement order by id',
    args: [],
  })) as Array<[number]>
  const discrepancyRows = (await control('db-query', {
    sql: 'select id from stock_discrepancy order by id',
    args: [],
  })) as Array<[number]>
  return {
    movementCount: rows.length,
    movementIds: rows.map((row) => Number(row[0])),
    discrepancyCount: discrepancyRows.length,
  }
}