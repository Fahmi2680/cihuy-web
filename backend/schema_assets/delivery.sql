CREATE TABLE delivery (duty_id INTEGER NOT NULL REFERENCES duty(id), receiver TEXT NOT NULL REFERENCES cashier(user), ref TEXT NOT NULL COLLATE NOCASE, qty INTEGER NOT NULL CHECK(typeof(qty)='integer' AND qty BETWEEN 1 AND 1000000), source TEXT NOT NULL DEFAULT 'Kiriman owner', received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(duty_id,ref));
-- #
CREATE TRIGGER delivery_guard BEFORE INSERT ON delivery WHEN NOT EXISTS (SELECT 1 FROM duty WHERE id=NEW.duty_id AND user=NEW.receiver AND closed IS NULL) BEGIN SELECT RAISE(ABORT,'Shift kasir tidak aktif'); END;
-- #
DROP VIEW stock;
-- #
CREATE VIEW stock AS SELECT 75 + (SELECT coalesce(sum(qty),0) FROM delivery) - 8*(SELECT coalesce(sum(qty),0) FROM sale) AS remaining;
