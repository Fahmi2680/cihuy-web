import { useCallback, useEffect, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import {
  createBackup,
  getBackupList,
  isApiError,
  restoreBackup,
  verifyBackup,
  type BackupManifest,
} from '@/api/client'
import { Button, Alert, LoadingSkeleton, EmptyState, StatusBadge } from '@/components/ui'
import { Header } from '@/components/layout/Header'

function formatRupiah(value: number): string {
  return new Intl.NumberFormat('id-ID', { style: 'currency', currency: 'IDR', maximumFractionDigits: 0 }).format(value)
}

export function BackupRecoveryPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [backups, setBackups] = useState<BackupManifest[]>([])
  const [selected, setSelected] = useState<BackupManifest | null>(null)
  const [backupPath, setBackupPath] = useState('')
  const [targetPath, setTargetPath] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await getBackupList()
      if (!res || res.ok !== true) throw new Error('Respons daftar backup tidak lengkap.')
      setBackups(res.items)
      setError(null)
    } catch {
      setError('Gagal memuat daftar backup.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void load() }, [load])

  const run = async (action: () => Promise<unknown>, success: string) => {
    setBusy(true); setError(null); setNotice(null)
    try {
      await action()
      setNotice(success)
      await load()
    } catch (error) {
      if (isApiError(error) && error.code === 'RESTORE_FORBIDDEN') {
        setError('Lokasi backup atau target tidak diizinkan. Gunakan direktori backup yang ditetapkan server.')
      } else if (isApiError(error) && error.status === 409) {
        setError('Lokasi pemulihan bentrok dengan data yang ada. Pilih target baru.')
      } else {
        setError('Operasi backup gagal. Periksa konfigurasi server dan coba lagi.')
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <Header title="Backup &amp; Recovery" onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-md max-w-6xl">
        {error && <Alert title="Backup &amp; recovery" variant="error" message={error} dismissible onDismiss={() => setError(null)} />}
        {notice && <Alert title="Selesai" variant="success" message={notice} dismissible onDismiss={() => setNotice(null)} />}

        <section className="rounded border border-border-outline-variant bg-surface-low p-gutter-md flex flex-col gap-gutter-sm">
          <h2 className="font-title text-title-lg">Backup &amp; restore terisolasi</h2>
          <div className="flex flex-wrap gap-gutter-sm">
            <Button variant="primary" size="sm" onClick={() => void run(() => createBackup().then((r) => { if (!r) throw new Error('backup gagal') }), 'Backup dibuat dan diverifikasi.')} disabled={busy}>Buat backup</Button>
            <Button variant="outline" size="sm" onClick={() => void load()} disabled={busy || loading}>Perbarui daftar</Button>
          </div>
          <p className="font-body text-body-sm text-on-surface-variant">
            Backup memakai SQLite backup API, lalu PRAGMA integrity_check dan foreign_key_check.
            Restore hanya ke path target terpisah; endpoint tidak menimpa database operasional.
          </p>
        </section>

        <section className="grid grid-cols-1 lg:grid-cols-2 gap-gutter-md">
          <div className="rounded border border-border-outline-variant p-gutter-md flex flex-col gap-gutter-sm">
            <h2 className="font-title text-title-lg">Daftar backup</h2>
            {loading ? <LoadingSkeleton rows={5} /> : backups.length === 0 ? <EmptyState icon="backup" title="Belum ada backup" description="Buat backup pertama." /> : (
              <ul className="flex flex-col gap-gutter-sm font-body text-body-sm">
                {backups.map((backup) => (
                  <li key={backup.backup_id} className="border-t border-border-outline-variant pt-gutter-sm first:border-0 first:pt-0">
                    <div className="flex flex-wrap items-center gap-gutter-sm">
                      <span className="font-medium">{backup.backup_id}</span>
                      <StatusBadge variant={backup.integrity_check === 'ok' && backup.foreign_key_check === 'ok' ? 'success' : 'warning'}>{backup.integrity_check === 'ok' ? 'Valid' : 'Perlu cek'}</StatusBadge>
                      <Button variant="secondary" size="sm" onClick={() => void run(() => verifyBackup(backup.backup_path).then((r) => { if (!r) throw new Error('verify gagal') }), 'Backup berhasil diverifikasi.')} disabled={busy}>Verifikasi</Button>
                      <Button variant="ghost" size="sm" onClick={() => { setSelected(backup); setBackupPath(backup.backup_path) }}>Pilih</Button>
                    </div>
                    <div className="text-on-surface-variant">{new Date(backup.created_at).toLocaleString('id-ID')} • {formatRupiah(backup.size_bytes)} • foto: {backup.photos_copied}</div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="rounded border border-border-outline-variant p-gutter-md flex flex-col gap-gutter-sm">
            <h2 className="font-title text-title-lg">Restore ke database sementara</h2>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">Path backup<input className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={backupPath} onChange={(e) => setBackupPath(e.target.value)} placeholder="/path/cihuy-...sqlite" /></label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">Path target (.sqlite, bukan database operasional)<input className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={targetPath} onChange={(e) => setTargetPath(e.target.value)} placeholder=".local/test/restore.sqlite" /></label>
            <Button variant="danger" size="sm" onClick={() => void run(() => restoreBackup(backupPath, targetPath).then((r) => { if (!r) throw new Error('restore gagal') }), 'Restore selesai dan smoke test lulus.')} disabled={busy || !backupPath || !targetPath}>Restore & smoke test</Button>
            <p className="font-body text-body-sm text-on-surface-variant">Restore menuliskan target terpisah; jika target sama dengan database operasional, server menolak dengan 403.</p>
          </div>
        </section>

        {selected && (
          <section className="rounded border border-border-outline-variant p-gutter-md flex flex-col gap-gutter-sm">
            <h2 className="font-title text-title-lg">Detail manifest</h2>
            <pre className="overflow-auto rounded bg-surface-lowest p-gutter-md font-body text-body-sm">{JSON.stringify(selected, null, 2)}</pre>
          </section>
        )}
      </main>
    </div>
  )
}