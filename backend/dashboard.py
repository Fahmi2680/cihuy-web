"""F2 dashboard projections of the web v4 ledger; called in one read snapshot."""
from datetime import date, datetime, timedelta, timezone
import re

from .schema import MigrationError, stock

BRANCH = 'PLAJU'  # The pilot site supported by the migrated stock view.
WIB = timezone(timedelta(hours=7), 'Asia/Jakarta')


def _utc_bounds(field, text):
    pattern = r'[0-9]{4}-[0-9]{2}' if field == 'period' else r'[0-9]{4}-[0-9]{2}-[0-9]{2}'
    try:
        if not isinstance(text, str) or not re.fullmatch(pattern, text):
            raise ValueError
        start = date.fromisoformat(text + '-01' if field == 'period' else text)
        if field == 'date':
            end = start + timedelta(days=1)
        elif start.month == 12:
            end = date(start.year + 1, 1, 1)
        else:
            end = date(start.year, start.month + 1, 1)
        return tuple(datetime.combine(day, datetime.min.time(), WIB).astimezone(timezone.utc)
                     .replace(tzinfo=None).isoformat(sep=' ') for day in (start, end))
    except (ValueError, OverflowError):
        raise ValueError('Periode atau tanggal tidak valid') from None


def sales_report(d, filters, *, seller=None, close=True):
    """Amounts use historical sale_item subtotals; cash = total - qr_amount.

    This keeps cash tenders (cash_amount, which may include change) out of
    revenue. QRIS is the actual QR portion; the remaining transaction value is
    cash collected after change.
    """
    try:
        if filters.keys() - {'date', 'period', 'shift_id', 'branch_id'}:
            raise ValueError('Filter laporan tidak dikenal')
        if filters.get('branch_id', BRANCH) != BRANCH:
            raise PermissionError('Cabang tidak diizinkan')
        where = ["s.branch_id=?", "s.status='aktif'"]
        params = [BRANCH]
        if seller is not None:
            where.append('s.seller=?')
            params.append(seller)
        if 'shift_id' in filters:
            sid = filters['shift_id']
            if type(sid) != int or isinstance(sid, bool) or not 1 <= sid <= 2**53 - 1:
                raise ValueError('shift_id tidak valid')
            where.append('s.duty_id=?')
            params.append(sid)
        for field in ('period', 'date'):
            if field in filters:
                start, end = _utc_bounds(field, filters[field])
                params.extend((start, end))
                where.append('s.created >= ? AND s.created < ?')
        scope = ' WHERE ' + ' AND '.join(where)
        # Count before joining line items: a two-item split sale is one sale.
        cash, qr, count = d.execute(
            'SELECT coalesce(sum(coalesce((SELECT sum(i.subtotal) FROM sale_item i WHERE i.sale_id=s.id), '
            's.cash_amount+s.qr_amount) - s.qr_amount),0), '
            'coalesce(sum(s.qr_amount),0), count(*) '
            'FROM sale s' + scope, params).fetchone()
        rows = d.execute(
            'SELECT s.id,s.duty_id shift_id,s.seller,'
            "strftime('%Y-%m-%dT%H:%M:%SZ',s.created) created,s.payment_method,s.cash_amount,s.qr_amount,"
            'coalesce((SELECT sum(i.subtotal) FROM sale_item i WHERE i.sale_id=s.id), '
            's.cash_amount+s.qr_amount) total,'
            "coalesce((SELECT group_concat(coalesce(i.historical_name,c.name) || ' x' || i.quantity, '; ') "
            "FROM sale_item i JOIN catalog c ON c.id=i.catalog_id WHERE i.sale_id=s.id), '-') items "
            'FROM sale s' + scope +
            ' ORDER BY s.created DESC,s.rowid DESC LIMIT 10', params)
        items = d.execute(
            'SELECT coalesce(i.historical_name,c.name),sum(i.quantity) FROM sale s '
            'JOIN sale_item i ON i.sale_id=s.id JOIN catalog c ON c.id=i.catalog_id'
            + scope + ' GROUP BY coalesce(i.historical_name,c.name)', params)
        return dict(
            branch=BRANCH,
            period=filters.get('period'),
            date=filters.get('date'),
            shift_id=filters.get('shift_id'),
            count=int(count),
            total=int(cash) + int(qr),
            tunai=int(cash),
            qr=int(qr),
            items=dict(items),
            recent_transactions=[dict(x) for x in rows],
        )
    finally:
        if close:
            d.close()


def dashboard_state(d, ctx):
    try:
        today = datetime.now(WIB).date().isoformat()
        owner = ctx['role'] == 'owner'
        active = d.execute(
            "SELECT id,slot,user,strftime('%Y-%m-%dT%H:%M:%SZ',opened) opened FROM duty "
            'WHERE branch_id=? AND closed IS NULL', (BRANCH,)).fetchone()
        state = 'none' if not active else ('own' if active['user'] == ctx['user'] else 'other')
        history = d.execute(
            'SELECT id,slot,cash_sales,qr_sales,phys_close-sys_close phys_diff,deposit-expected cash_diff,cash_diff_reason '
            'FROM summary WHERE branch_id=? AND closed IS NOT NULL' + ('' if owner else ' AND user=?') +
            ' ORDER BY id DESC LIMIT 30',
            (BRANCH,) if owner else (BRANCH, ctx['user']))
        active_report = None
        if active and (owner or state == 'own'):
            active_report = sales_report(
                d, {'shift_id': active['id']},
                seller=None if owner else ctx['user'],
                close=False,
            )
        return dict(
            branch=BRANCH,
            stock=stock(d),
            role=ctx['role'],
            supports_delivery=True,
            active=dict(active) if active and (owner or state == 'own') else None,
            busy=state == 'other',
            shift_state=state,
            business_date=today,
            history=[dict(x) for x in history],
            discrepancy_count=(d.execute("select count(*) from stock_discrepancy where check_status='pending'").fetchone()[0] if owner else None),
            active_shift_report=active_report,
            report=sales_report(d, {'date': today}, seller=None if owner else ctx['user']),
        )
    finally:
        d.close()
