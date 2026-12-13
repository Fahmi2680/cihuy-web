CREATE TABLE catalog(id INTEGER PRIMARY KEY, name TEXT NOT NULL, price INTEGER NOT NULL);
-- #
INSERT INTO catalog VALUES (0,'Dimsum Mentai',20000),(1,'Dimsum Mentai Keju',25000),(2,'Dimsum Mentai Mozarella',28000),(3,'Dimsum Mix',30000),(4,'Dimsum Bakar',20000);
-- #
CREATE TABLE sale(id TEXT PRIMARY KEY NOT NULL,menu INTEGER NOT NULL,qty INTEGER NOT NULL CHECK(qty BETWEEN 1 AND 1000),method TEXT NOT NULL CHECK(method IN ('Tunai','QRIS')),received INTEGER NOT NULL CHECK(received>=0),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
-- #
CREATE VIEW stock AS SELECT 75-8*coalesce(sum(qty),0) AS remaining FROM sale;
-- #
CREATE TRIGGER check_sale BEFORE INSERT ON sale BEGIN
 SELECT CASE WHEN NOT EXISTS(SELECT 1 FROM catalog WHERE id=NEW.menu) THEN RAISE(ABORT,'Menu tidak tersedia') END;
 SELECT CASE WHEN NEW.qty*8>(SELECT remaining FROM stock) THEN RAISE(ABORT,'Stok tidak cukup') END;
 SELECT CASE WHEN NEW.method='Tunai' AND NEW.received<NEW.qty*(SELECT price FROM catalog WHERE id=NEW.menu) THEN RAISE(ABORT,'Uang tunai kurang') END;
END;
-- #
CREATE VIEW receipt AS SELECT s.rowid AS seq,s.id,c.name,s.qty,s.method,s.created,s.qty*c.price AS total, CASE WHEN s.method='Tunai' THEN s.received-s.qty*c.price ELSE 0 END AS change_due FROM sale s JOIN catalog c ON s.menu=c.id;
