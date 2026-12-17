"""Read-only inventory calculations for F3-EXT (FR-EXT-INV-003).

The helpers in this module are intentionally side-effect free so F4 can reuse
the same business rules for sale validation without duplicating ledger logic.
"""

from __future__ import annotations

from typing import Any

APPROVED_BRANCH = "PLAJU"
SHARED_STOCK_ID = 5
ACTIVE_DISCREPANCY_STATUSES = ("pending", "recount_required")


def _book_stock(d, catalog_id: int) -> int:
    row = d.execute(
        "select coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity "
        "else -quantity end),0) from stock_movement "
        "where branch_id=? and catalog_id=?",
        (APPROVED_BRANCH, catalog_id),
    ).fetchone()
    return int(row[0] or 0)


def _active_case(d, catalog_id: int):
    return d.execute(
        "select id,check_status,anchor_physical,anchor_book_stock,case_version "
        "from stock_discrepancy where catalog_id=? "
        "and check_status in ('pending','recount_required') order by id desc limit 1",
        (catalog_id,),
    ).fetchone()


def independent_snapshot(d, catalog_id: int) -> dict[str, Any]:
    """Book/projected/safe values for one independent stock holder."""
    book = _book_stock(d, catalog_id)
    case = _active_case(d, catalog_id)
    if case is None:
        return {
            "book_stock": book,
            "pending_delta": 0,
            "projected_physical": book,
            "safe_available": book,
            "case_status": None,
            "case_version": None,
        }
    _, status, anchor_physical, anchor_book, case_version = case
    anchor_physical = int(anchor_physical)
    anchor_book = int(anchor_book)
    projected = anchor_physical + (book - anchor_book)
    safe = max(0, min(book, projected))
    return {
        "book_stock": book,
        "pending_delta": projected - book,
        "projected_physical": projected,
        "safe_available": safe,
        "case_status": status,
        "case_version": int(case_version) if case_version is not None else None,
    }


def shared_pool_available(d, package_id: int) -> int:
    """Available units of a package from its canonical composition.

    Every component must be an active independent holder; a package with an
    inactive, missing, or non-independent component has zero sellable
    availability while preserving the component ledger. Availability is the
    minimum floor(safe_available(component) / composition quantity).
    """
    package = d.execute(
        "select is_active,stock_mode from catalog where id=?",
        (int(package_id),),
    ).fetchone()
    if package is None:
        return 0
    package_active, package_mode = package
    if not bool(package_active) or package_mode != "shared_pool":
        return 0

    rows = d.execute(
        "select component_id,quantity from package_composition where package_id=?",
        (int(package_id),),
    ).fetchall()
    if not rows:
        return 0

    available: int | None = None
    for component_id, quantity in rows:
        component_id = int(component_id)
        quantity = int(quantity)
        if quantity <= 0:
            return 0
        component = d.execute(
            "select is_active,stock_mode from catalog where id=?",
            (component_id,),
        ).fetchone()
        if component is None:
            return 0
        component_active, component_mode = component
        if not bool(component_active) or component_mode != "independent":
            return 0
        snapshot = independent_snapshot(d, component_id)
        unit = snapshot["safe_available"] // quantity
        available = unit if available is None else min(available, unit)
    return int(available or 0)


def inventory_rows(d) -> list[dict[str, Any]]:
    """Build the read-only inventory projection for branch PLAJU."""
    rows = d.execute(
        "select id,name,unit,stock_mode,is_internal,is_active from catalog "
        "where branch_id=? order by id",
        (APPROVED_BRANCH,),
    ).fetchall()
    result: list[dict[str, Any]] = []
    for catalog_id, name, unit, stock_mode, is_internal, is_active in rows:
        is_internal = bool(is_internal)
        is_active = bool(is_active)
        if stock_mode == "independent":
            snap = independent_snapshot(d, int(catalog_id))
            result.append(
                {
                    "catalog_id": int(catalog_id),
                    "name": name,
                    "unit": unit,
                    "stock_mode": stock_mode,
                    "is_internal": is_internal,
                    "system_quantity": snap["book_stock"],
                    "book_stock": snap["book_stock"],
                    "pending_delta": snap["pending_delta"],
                    "projected_physical": snap["projected_physical"],
                    "safe_available": snap["safe_available"],
                    "available_quantity": snap["safe_available"],
                    "can_receive": True,
                    "can_sell": not is_internal and is_active,
                    "case_status": snap["case_status"],
                    "case_version": snap["case_version"],
                }
            )
        elif stock_mode == "shared_pool":
            available = shared_pool_available(d, int(catalog_id))
            result.append(
                {
                    "catalog_id": int(catalog_id),
                    "name": name,
                    "unit": unit,
                    "stock_mode": stock_mode,
                    "is_internal": is_internal,
                    "system_quantity": None,
                    "book_stock": None,
                    "pending_delta": None,
                    "projected_physical": None,
                    "safe_available": available,
                    "available_quantity": available,
                    "can_receive": False,
                    "can_sell": not is_internal and is_active and available > 0,
                    "case_status": None,
                    "case_version": None,
                }
            )
        else:
            result.append(
                {
                    "catalog_id": int(catalog_id),
                    "name": name,
                    "unit": unit,
                    "stock_mode": stock_mode,
                    "is_internal": is_internal,
                    "system_quantity": None,
                    "book_stock": None,
                    "pending_delta": None,
                    "projected_physical": None,
                    "safe_available": None,
                    "available_quantity": None,
                    "can_receive": False,
                    "can_sell": is_active,
                    "case_status": None,
                    "case_version": None,
                }
            )
    return result


def catalog_row(d, catalog_id: int) -> dict[str, Any] | None:
    """Read one catalog row as a dict, or None."""
    row = d.execute(
        "select id,name,price,type,unit,branch_id,is_active,stock_mode,is_internal "
        "from catalog where id=?",
        (int(catalog_id),),
    ).fetchone()
    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


def safe_available(d, catalog_id: int) -> int | None:
    """Safe sellable quantity for one holder.

    Returns None for untracked products (no capacity constraint), 0 for
    inactive/internal/non-existent products, and the F3 safe projection for
    independent/shared_pool holders. Pending discrepancy is included through
    independent_snapshot/shared_pool_available.
    """
    row = catalog_row(d, catalog_id)
    if row is None:
        return 0
    if not bool(row["is_active"]) or bool(row["is_internal"]):
        # Internal products are not sellable, but can be components of a
        # shared package; callers that need components use expand_sale_requirements.
        if catalog_id != SHARED_STOCK_ID:
            return 0
    mode = row["stock_mode"]
    if mode == "independent":
        return int(independent_snapshot(d, int(catalog_id))["safe_available"])
    if mode == "shared_pool":
        return int(shared_pool_available(d, int(catalog_id)))
    if mode == "untracked":
        return None
    return 0


def expand_sale_requirements(
    d, items: list[dict[str, int]]
) -> tuple[dict[int, int], list[tuple[int, str]], set[int]]:
    """Aggregate cart demand by physical holder before stock validation.

    Independent products consume themselves. Shared_pool packages expand to
    their independent components and aggregate with any other line using the
    same holder. Untracked products require no stock and create no movement.
    Returns (requirements, invalid_lines); invalid_lines uses catalog_id and a
    human-readable reason. A package with an inactive/missing/non-independent
    component is invalid as a whole.
    """
    requirements: dict[int, int] = {}
    invalid: list[tuple[int, str]] = []
    component_ids: set[int] = set()
    for item in items:
        catalog_id = int(item["catalog_id"])
        qty = int(item["qty"])
        row = catalog_row(d, catalog_id)
        if row is None:
            invalid.append((catalog_id, "produk tidak ditemukan"))
            continue
        if not bool(row["is_active"]) or bool(row["is_internal"]):
            invalid.append((catalog_id, "produk tidak aktif atau internal"))
            continue
        mode = row["stock_mode"]
        if mode == "independent":
            requirements[catalog_id] = requirements.get(catalog_id, 0) + qty
        elif mode == "untracked":
            continue
        elif mode == "shared_pool":
            components = d.execute(
                "select component_id,quantity from package_composition where package_id=?",
                (catalog_id,),
            ).fetchall()
            if not components:
                invalid.append((catalog_id, "paket tanpa komposisi"))
                continue
            component_ids.update(int(component_id) for component_id, _ in components)
            package_invalid = False
            for component_id, component_qty in components:
                component_id = int(component_id)
                component_qty = int(component_qty)
                if component_qty <= 0:
                    invalid.append((catalog_id, "komponen paket tidak valid"))
                    package_invalid = True
                    break
                component = catalog_row(d, component_id)
                if component is None or not bool(component["is_active"]):
                    invalid.append((catalog_id, "komponen paket tidak aktif/tidak ditemukan"))
                    package_invalid = True
                    break
                if component["stock_mode"] != "independent":
                    invalid.append((catalog_id, "komponen paket bukan holder independent"))
                    package_invalid = True
                    break
                requirements[component_id] = (
                    requirements.get(component_id, 0) + qty * component_qty
                )
            if package_invalid:
                continue
        else:
            invalid.append((catalog_id, "stock_mode tidak dikenal"))
    return requirements, invalid, component_ids