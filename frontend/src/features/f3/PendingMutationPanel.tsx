// Panel ringkas R03 untuk rekonsiliasi manual. Panel tidak pernah membuka kunci
// hanya karena tombol pemeriksaan ditekan; operator harus memilih hasil dan menegaskan bukti.
import { Button } from '@/components/ui'

export type ManualOutcome = 'recorded' | 'not_recorded'

interface PendingMutationPanelProps {
  title: string
  summary: string
  checkLabel: string
  onCheck: () => void
  checking?: boolean
  evidenceText: string | null
  evidenceFailed?: boolean
  outcome: ManualOutcome | null
  onOutcomeChange: (outcome: ManualOutcome) => void
  attested: boolean
  onAttestedChange: (value: boolean) => void
  onComplete: () => void
  completeLabel?: string
  completeDisabled?: boolean
  expectedOutcome?: ManualOutcome | null
  showOutcomeOptions?: boolean
  note?: string
}

export function PendingMutationPanel({
  title,
  summary,
  checkLabel,
  onCheck,
  checking = false,
  evidenceText,
  evidenceFailed = false,
  outcome,
  onOutcomeChange,
  attested,
  onAttestedChange,
  onComplete,
  completeLabel = 'Selesai — mulai dari formulir kosong',
  completeDisabled = false,
  expectedOutcome = null,
  showOutcomeOptions = true,
  note,
}: PendingMutationPanelProps) {
  const evidenceReady = Boolean(evidenceText) && !evidenceFailed && expectedOutcome !== null
  const canComplete = evidenceReady && outcome !== null && attested && !completeDisabled && outcome === expectedOutcome
  const showOptions = showOutcomeOptions !== false
  return (
    <section aria-label={title} className="flex flex-col gap-gutter-sm rounded border border-error bg-error-container p-gutter-md text-on-error-container">
      <h2 className="font-title text-title-md">{title}</h2>
      <p className="font-body text-body-sm">{summary}</p>
      <p className="font-body text-body-sm">Formulir, tombol kirim, dan identitas operasi asli dikunci. Jangan mengirim ulang data yang sama.</p>
      {note && <p className="font-body text-body-sm">{note}</p>}
      <div>
        <Button type="button" variant="primary" onClick={onCheck} loading={checking} disabled={checking}>{checkLabel}</Button>
      </div>
      {evidenceText && (
        <p role="status" className={evidenceFailed ? 'font-body text-body-sm font-semibold' : 'font-body text-body-sm'}>{evidenceText}</p>
      )}
      {!evidenceReady && (
        <p className="font-body text-body-sm">Penyelesaian hanya aktif setelah pemeriksaan bukti berhasil dan hasilnya tidak bertentangan.</p>
      )}
      {showOptions && (
        <fieldset className="flex flex-col gap-gutter-xs">
          <legend className="font-label text-label-md">Hasil pemeriksaan bukti</legend>
          <label className="flex min-h-[44px] items-center gap-gutter-sm font-body text-body-sm">
            <input type="radio" name={`pending-outcome-${title}`} checked={outcome === 'recorded'} onChange={() => onOutcomeChange('recorded')} />
            Sudah tercatat di server
          </label>
          <label className="flex min-h-[44px] items-center gap-gutter-sm font-body text-body-sm">
            <input type="radio" name={`pending-outcome-${title}`} checked={outcome === 'not_recorded'} onChange={() => onOutcomeChange('not_recorded')} />
            Belum tercatat di server
          </label>
        </fieldset>
      )}
      {expectedOutcome && outcome && outcome !== expectedOutcome && (
        <p className="font-body text-body-sm font-semibold">Pilihan hasil harus sesuai bukti pemeriksaan terakhir.</p>
      )}
      <label className="flex min-h-[44px] items-start gap-gutter-sm font-body text-body-sm">
        <input type="checkbox" checked={attested} onChange={(event) => onAttestedChange(event.target.checked)} className="mt-1" />
        <span>Saya sudah memeriksa bukti di atas dan yakin dengan pilihan hasil ini.</span>
      </label>
      <div>
        <Button type="button" variant="secondary" onClick={onComplete} disabled={!canComplete}>{completeLabel}</Button>
      </div>
    </section>
  )
}
