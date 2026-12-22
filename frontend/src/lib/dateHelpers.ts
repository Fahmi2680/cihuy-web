import type { PeriodOption } from '@/types/index';

const WIB_ZONE = 'Asia/Jakarta';

/** Tanggal YYYY-MM-DD menurut Asia/Jakarta (WIB), bukan waktu lokal mesin. */
export function todayISO() {
  return new Date().toLocaleString('sv-SE', { timeZone: WIB_ZONE }).slice(0, 10);
}

/** 7 tanggal WIB, urutan paling lama ke hari ini (untuk 7 permintaan date terpisah). */
export function last7DaysWIB(): string[] {
  const today = todayISO();
  const dates: string[] = [];
  const base = new Date(today + 'T00:00:00');
  for (let i = 6; i >= 0; i--) {
    const d = new Date(base);
    d.setDate(d.getDate() - i);
    dates.push(d.toLocaleString('sv-SE', { timeZone: WIB_ZONE }).slice(0, 10));
  }
  return dates;
}

export function periodRequest(value: PeriodOption) {
  const today = todayISO();
  switch (value) {
    case 'today': return { date: today };
    case 'yesterday': {
      const d = new Date(); d.setDate(d.getDate() - 1);
      return { date: d.toLocaleString('sv-SE', { timeZone: WIB_ZONE }).slice(0, 10) };
    }
    case 'last7days': return { date_from: last7DaysWIB()[0], date_to: today };
    default: return { period: today.slice(0, 7) };
  }
}