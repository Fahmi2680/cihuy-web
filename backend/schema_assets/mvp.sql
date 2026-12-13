-- Migrasi skema v2 -> v3: MVP POS & Inventori Dimsum Mentai Cihuy
-- Mendukung: multi-cabang, paket dengan komposisi, kombinasi tunai+QRIS,
-- foto bukti QRIS, koreksi, rekonsiliasi QRIS, dan stok per cabang.

-- 1. Tabel cabang
CREATE TABLE branch(
 id TEXT PRIMARY KEY NOT NULL,
 name TEXT NOT NULL,
 is_active INTEGER NOT NULL DEFAULT 1
);
-- #

-- Cabang default untuk pilot
INSERT INTO branch VALUES('PLAJU','Dimsum Mentai Cihuy Plaju',1);
-- #

-- 2. Perpanjang catalog: tambah branch_id, type, unit, is_active
ALTER TABLE catalog ADD COLUMN branch_id TEXT NOT NULL DEFAULT 'PLAJU';
-- #
ALTER TABLE catalog ADD COLUMN type TEXT NOT NULL DEFAULT 'paket' CHECK(type IN ('eceran','paket'));
-- #
ALTER TABLE catalog ADD COLUMN unit TEXT NOT NULL DEFAULT 'pcs';
-- #
ALTER TABLE catalog ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1;
-- #

-- 3. Komposisi paket (paket -> komponen produk + jumlah)
CREATE TABLE package_composition(
 package_id INTEGER NOT NULL REFERENCES catalog(id),
 component_id INTEGER NOT NULL REFERENCES catalog(id),
 quantity INTEGER NOT NULL CHECK(quantity > 0),
 PRIMARY KEY(package_id, component_id)
);
-- #

-- Stok gabungan dimsum (komponen untuk semua paket, id=5)
INSERT INTO catalog VALUES(5,'Stok Gabungan Dimsum',0,'PLAJU','eceran','buah',1);
-- #

-- Setiap paket mengurangi stok gabungan 8 buah
INSERT INTO package_composition VALUES(0,5,8),(1,5,8),(2,5,8),(3,5,8),(4,5,8);
-- #

-- 4. Perpanjang cashier: tambah role dan is_active
ALTER TABLE cashier ADD COLUMN role TEXT NOT NULL DEFAULT 'kasir' CHECK(role IN ('owner','kasir'));
-- #
ALTER TABLE cashier ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1;
-- #

-- 5. Perpanjang duty: tambah branch_id
ALTER TABLE duty ADD COLUMN branch_id TEXT NOT NULL DEFAULT 'PLAJU';
-- #

-- 6. Perpanjang sale: tambah branch_id, payment_method, cash_amount, qr_amount, qr_photo_ref, status
ALTER TABLE sale ADD COLUMN branch_id TEXT NOT NULL DEFAULT 'PLAJU';
-- #
ALTER TABLE sale ADD COLUMN payment_method TEXT NOT NULL DEFAULT 'Tunai' CHECK(payment_method IN ('Tunai','QRIS','Kombinasi'));
-- #
ALTER TABLE sale ADD COLUMN cash_amount INTEGER NOT NULL DEFAULT 0 CHECK(cash_amount>=0);
-- #
ALTER TABLE sale ADD COLUMN qr_amount INTEGER NOT NULL DEFAULT 0 CHECK(qr_amount>=0);
-- #
ALTER TABLE sale ADD COLUMN qr_photo_ref TEXT;
-- #
ALTER TABLE sale ADD COLUMN status TEXT NOT NULL DEFAULT 'aktif' CHECK(status IN ('aktif','batal'));
-- #

-- 7. Detail item transaksi (gantikan kolom menu tunggal di sale)
CREATE TABLE sale_item(
 sale_id TEXT NOT NULL REFERENCES sale(id),
 catalog_id INTEGER NOT NULL REFERENCES catalog(id),
 quantity INTEGER NOT NULL CHECK(quantity > 0),
 historical_price INTEGER NOT NULL CHECK(historical_price>=0),
 subtotal INTEGER NOT NULL CHECK(subtotal>=0),
 PRIMARY KEY(sale_id, catalog_id)
);
-- #

-- 8. Pergerakan stok (actor dijalani oleh aplikasi, bukan DB constraint pada migrasi awal)
CREATE TABLE stock_movement(
 id INTEGER PRIMARY KEY,
 branch_id TEXT NOT NULL,
 catalog_id INTEGER NOT NULL REFERENCES catalog(id),
 type TEXT NOT NULL CHECK(type IN ('awal','masuk','keluar','penyesuaian')),
 quantity INTEGER NOT NULL,
 time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 actor TEXT NOT NULL,
 reference_id TEXT,
 reason TEXT
);
-- #

-- Stok awal gabungan dimsum: 75 buah
INSERT INTO stock_movement(branch_id,catalog_id,type,quantity,actor,reason) VALUES('PLAJU',5,'awal',75,'sistem','Stok awal gabungan dimsum');
-- #

-- 9. Koreksi transaksi/stok
CREATE TABLE correction(
 id INTEGER PRIMARY KEY,
 reference_type TEXT NOT NULL CHECK(reference_type IN ('sale','stock_movement')),
 reference_id TEXT NOT NULL,
 reason TEXT NOT NULL,
 actor TEXT NOT NULL,
 time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- #

-- 10. Rekonsiliasi QRIS
CREATE TABLE qr_reconciliation(
 id INTEGER PRIMARY KEY,
 branch_id TEXT NOT NULL REFERENCES branch(id),
 period TEXT NOT NULL,
 pos_qr_total INTEGER NOT NULL DEFAULT 0,
 merchant_qr_total INTEGER NOT NULL DEFAULT 0,
 difference INTEGER NOT NULL,
 note TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- #

-- 14. Ganti view stock: sisa stok gabungan dimsum (satu baris)
DROP VIEW IF EXISTS stock;
-- #
CREATE VIEW stock AS
SELECT COALESCE((
    SELECT SUM(
        CASE sm.type
            WHEN 'awal'  THEN sm.quantity
            WHEN 'masuk' THEN sm.quantity
            ELSE -sm.quantity
        END
    )
    FROM stock_movement sm
    WHERE sm.catalog_id = (SELECT id FROM catalog WHERE name='Stok Gabungan Dimsum')
), 0) AS remaining;
-- #

-- 12. Hapus trigger lama yang merujuk ke skema v2
DROP TRIGGER IF EXISTS check_sale;
-- #

-- 14. Trigger integritas dasar untuk sale_item (produk harus aktif, validasi stok di Python)
CREATE TRIGGER check_sale_item_active BEFORE INSERT ON sale_item
BEGIN
  SELECT CASE
    WHEN NOT EXISTS(SELECT 1 FROM catalog WHERE id=NEW.catalog_id AND is_active=1)
    THEN RAISE(ABORT,'Produk tidak tersedia atau tidak aktif')
  END;
END;
-- #

-- Trigger cek stok tidak negatif pada stock_movement keluar
CREATE TRIGGER check_stock_non_negative BEFORE INSERT ON stock_movement
WHEN NEW.type = 'keluar' AND NEW.catalog_id = (SELECT id FROM catalog WHERE name = 'Stok Gabungan Dimsum')
BEGIN
  SELECT CASE
    WHEN (
      SELECT COALESCE(SUM(
        CASE sm.type
          WHEN 'awal'  THEN sm.quantity
          WHEN 'masuk' THEN sm.quantity
          ELSE -sm.quantity
        END
      ), 0)
      FROM stock_movement sm
      WHERE sm.catalog_id = NEW.catalog_id
    ) - NEW.quantity < 0
    THEN RAISE(ABORT, 'Stok tidak cukup')
  END;
END;
-- #

-- 14. Versi skema
PRAGMA user_version=3;
