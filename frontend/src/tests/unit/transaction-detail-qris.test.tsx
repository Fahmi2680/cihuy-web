import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { TransactionDetailPage } from '@/features/f6/TransactionDetailPage'
import { getTransactionDetail, uploadPhoto } from '@/api/client'
import type { TransactionDetailResponse } from '@/api/client'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/client')>()
  return {
    ...actual,
    getTransactionDetail: vi.fn(),
    uploadPhoto: vi.fn(),
  }
})

const makeDetail = (
  sale: Record<string, unknown> = {},
  evidence: TransactionDetailResponse['evidence'] = null,
): TransactionDetailResponse => ({
  ok: true,
  sale: {
    id: 'S-1',
    status: 'aktif',
    created: '2026-12-19T10:00:00+07:00',
    seller: 'kasir',
    payment_method: 'Tunai',
    qr_amount: 0,
    ...sale,
  },
  items: [],
  stock_movements: [],
  corrections: [],
  evidence,
  totals: { gross: 10000, refund_total: 0, net: 10000, correction_count: 0 },
})

async function renderDetail(detail: TransactionDetailResponse) {
  vi.mocked(getTransactionDetail).mockResolvedValue(detail)
  const view = render(
    <MemoryRouter initialEntries={['/transactions/S-1']}>
      <Routes>
        <Route path="/transactions/:saleKey" element={<TransactionDetailPage />} />
      </Routes>
    </MemoryRouter>,
  )
  await screen.findByText('Detail Transaksi')
  return view
}

const uploadHeading = () => screen.queryByRole('heading', { name: 'Upload bukti QRIS' })

beforeEach(() => {
  vi.mocked(getTransactionDetail).mockReset()
  vi.mocked(uploadPhoto).mockReset()
})

afterEach(() => cleanup())

describe('TransactionDetailPage — conditional Upload Bukti QRIS', () => {
  it('menyembunyikan upload untuk transaksi Tunai murni (QRIS 0)', async () => {
    await renderDetail(makeDetail({ payment_method: 'Tunai', qr_amount: 0 }))
    expect(uploadHeading()).not.toBeInTheDocument()
  })

  it('menampilkan upload untuk transaksi QRIS dengan nominal > 0', async () => {
    await renderDetail(makeDetail({ payment_method: 'QRIS', qr_amount: 5000 }))
    expect(uploadHeading()).toBeInTheDocument()
  })

  it('menampilkan upload untuk transaksi Kombinasi dengan QRIS > 0', async () => {
    await renderDetail(makeDetail({ payment_method: 'Kombinasi', qr_amount: 25000 }))
    expect(uploadHeading()).toBeInTheDocument()
  })

  it('menyembunyikan upload untuk transaksi Kombinasi dengan QRIS 0', async () => {
    await renderDetail(makeDetail({ payment_method: 'Kombinasi', qr_amount: 0 }))
    expect(uploadHeading()).not.toBeInTheDocument()
  })

  it('menyembunyikan upload jika nominal QRIS 0 walau label metode QRIS', async () => {
    await renderDetail(makeDetail({ payment_method: 'QRIS', qr_amount: 0 }))
    expect(uploadHeading()).not.toBeInTheDocument()
  })

  it('mengikuti fallback 0 untuk transaksi legacy tanpa field qr_amount', async () => {
    const detail = makeDetail({ payment_method: 'QRIS' })
    delete (detail.sale as Record<string, unknown>).qr_amount
    await renderDetail(detail)
    expect(uploadHeading()).not.toBeInTheDocument()
  })

  it('mengikuti fallback 0 untuk transaksi legacy dengan qr_amount null', async () => {
    await renderDetail(makeDetail({ payment_method: 'QRIS', qr_amount: null }))
    expect(uploadHeading()).not.toBeInTheDocument()
  })

  it('menyembunyikan upload dan menampilkan card bukti jika qr_photo_ref/evidence sudah ada', async () => {
    await renderDetail(makeDetail(
      { payment_method: 'QRIS', qr_amount: 5000, qr_photo_ref: 'photo/proof.pdf' },
      { photo_ref: 'photo/proof.pdf', review_status: 'menunggu' },
    ))
    expect(uploadHeading()).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Bukti QRIS' })).toBeVisible()
    expect(screen.getByTestId('qris-evidence-card')).toBeVisible()
    expect(screen.getByText('Bukti pembayaran sudah diunggah.')).toBeVisible()
    expect(screen.getByText('menunggu')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Lihat bukti' })).toHaveAttribute('href', '/api/photo/photo/proof.pdf')
  })

  it('memakai fallback qr_photo_ref bila evidence tidak tersedia', async () => {
    await renderDetail(makeDetail({
      payment_method: 'Kombinasi',
      qr_amount: 25000,
      qr_photo_ref: 'photo/legacy.jpg',
    }))
    expect(uploadHeading()).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Bukti QRIS' })).toBeVisible()
    expect(screen.getByText('Bukti pembayaran sudah diunggah.')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Lihat bukti' })).toHaveAttribute('href', '/api/photo/photo/legacy.jpg')
  })

  it('upload PDF berhasil langsung menyembunyikan form dan menampilkan card tanpa reload manual', async () => {
    const before = makeDetail({ payment_method: 'QRIS', qr_amount: 5000 })
    const after = makeDetail(
      { payment_method: 'QRIS', qr_amount: 5000, qr_photo_ref: 'photo/uploaded.pdf' },
      { photo_ref: 'photo/uploaded.pdf', review_status: 'menunggu', original_name: 'bukti.pdf' },
    )
    vi.mocked(getTransactionDetail)
      .mockResolvedValueOnce(before)
      .mockResolvedValue(after)
    vi.mocked(uploadPhoto).mockResolvedValue({
      ok: true,
      sale_id: 'S-1',
      photo_ref: 'photo/uploaded.pdf',
      original_name: 'bukti.pdf',
      content_type: 'application/pdf',
      size_bytes: 100,
      sha256: 'a'.repeat(64),
      uploaded_by: 'kasir',
      uploaded_at: '2026-12-19T10:05:00+07:00',
      review_status: 'menunggu',
      download_url: '/api/photo/photo/uploaded.pdf',
    })

    render(
      <MemoryRouter initialEntries={['/transactions/S-1']}>
        <Routes>
          <Route path="/transactions/:saleKey" element={<TransactionDetailPage />} />
        </Routes>
      </MemoryRouter>,
    )
    await screen.findByText('Detail Transaksi')
    expect(uploadHeading()).toBeVisible()

    const file = new File(['%PDF-1.7\nproof'], 'bukti.pdf', { type: 'application/pdf' })
    const input = document.querySelector('input[type="file"]') as HTMLInputElement
    fireEvent.change(input, { target: { files: [file] } })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Upload' })).not.toBeDisabled())
    fireEvent.click(screen.getByRole('button', { name: 'Upload' }))

    expect(await screen.findByText('Bukti pembayaran sudah diunggah.')).toBeVisible()
    expect(uploadHeading()).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Bukti QRIS' })).toBeVisible()
    expect(screen.getByRole('link', { name: 'Lihat bukti' })).toHaveAttribute('href', '/api/photo/photo/uploaded.pdf')
    expect(uploadPhoto).toHaveBeenCalledWith('S-1', file)
    expect(getTransactionDetail).toHaveBeenCalledTimes(2)
  })

  it('setelah refresh/remount dengan bukti tersimpan, form tetap tersembunyi', async () => {
    const detail = makeDetail(
      { payment_method: 'QRIS', qr_amount: 5000, qr_photo_ref: 'photo/proof.pdf' },
      { photo_ref: 'photo/proof.pdf', review_status: 'menunggu' },
    )
    const first = await renderDetail(detail)
    expect(uploadHeading()).not.toBeInTheDocument()
    first.unmount()
    await renderDetail(detail)
    expect(uploadHeading()).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Bukti QRIS' })).toBeVisible()
    expect(screen.getByText('Bukti pembayaran sudah diunggah.')).toBeVisible()
  })

  it('Kombinasi QRIS positif tanpa bukti tetap menampilkan form upload', async () => {
    await renderDetail(makeDetail({ payment_method: 'Kombinasi', qr_amount: 25000 }))
    expect(uploadHeading()).toBeInTheDocument()
    expect(screen.queryByTestId('qris-evidence-card')).not.toBeInTheDocument()
  })
})
