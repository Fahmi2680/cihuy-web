CREATE TABLE cashier(user TEXT PRIMARY KEY NOT NULL, salt BLOB NOT NULL, hash BLOB NOT NULL);
-- #
CREATE TABLE duty(id INTEGER PRIMARY KEY,user TEXT NOT NULL REFERENCES cashier(user),slot TEXT NOT NULL CHECK(slot IN ('Pagi','Sore')),opened TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,sys_open INTEGER NOT NULL,phys_open INTEGER NOT NULL CHECK(phys_open>=0),float_cash INTEGER NOT NULL CHECK(float_cash>=0),closed TEXT,sys_close INTEGER,phys_close INTEGER CHECK(phys_close>=0),expenses INTEGER CHECK(expenses>=0),deposit INTEGER CHECK(deposit>=0));
-- #
CREATE TRIGGER one_open BEFORE INSERT ON duty WHEN EXISTS(SELECT 1 FROM duty WHERE closed IS NULL) BEGIN SELECT RAISE(ABORT,'Masih ada shift aktif'); END;
-- #
ALTER TABLE sale ADD COLUMN duty_id INTEGER REFERENCES duty(id);
-- #
ALTER TABLE sale ADD COLUMN seller TEXT REFERENCES cashier(user);
-- #
CREATE TRIGGER sale_duty BEFORE INSERT ON sale WHEN NOT EXISTS(SELECT 1 FROM duty WHERE id=NEW.duty_id AND user=NEW.seller AND closed IS NULL) BEGIN SELECT RAISE(ABORT,'Shift kasir tidak aktif'); END;
-- #
CREATE INDEX by_duty ON sale(duty_id);
-- #
ALTER TABLE sale ADD COLUMN payment_method TEXT NOT NULL DEFAULT 'Tunai' CHECK(payment_method IN ('Tunai','QRIS','Kombinasi'));
-- #
ALTER TABLE sale ADD COLUMN cash_amount INTEGER NOT NULL DEFAULT 0 CHECK(cash_amount>=0);
-- #
ALTER TABLE sale ADD COLUMN qr_amount INTEGER NOT NULL DEFAULT 0 CHECK(qr_amount>=0);
-- #
ALTER TABLE sale ADD COLUMN status TEXT NOT NULL DEFAULT 'aktif' CHECK(status IN ('aktif','batal'));
-- #
CREATE VIEW summary AS SELECT v.*,float_cash+cash_sales-coalesce(expenses,0) AS expected FROM (SELECT d.*,coalesce(sum(CASE WHEN COALESCE(s.method, s.payment_method)='Tunai' THEN COALESCE(NULLIF(s.cash_amount, 0), s.qty * (SELECT price FROM catalog WHERE id=s.menu)) ELSE 0 END),0) AS cash_sales,coalesce(sum(CASE WHEN COALESCE(s.method, s.payment_method)='QRIS' THEN COALESCE(NULLIF(s.qr_amount, 0), s.qty * (SELECT price FROM catalog WHERE id=s.menu)) ELSE 0 END),0) AS qr_sales FROM duty d LEFT JOIN sale s ON s.duty_id=d.id AND s.status='aktif' GROUP BY d.id) v;
