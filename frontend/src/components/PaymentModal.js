import React, { useState, useEffect } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { useApp } from '../context/AppContext.js';
import { formatRupiah } from '../utils/format.js';

export function PaymentModal() {
  const { pendingPayment, setPendingPayment, completePayment, paymentSubmitting } = useApp();
  const [selectedMethod, setSelectedMethod] = useState('QRIS');
  const [secondsLeft, setSecondsLeft] = useState(900);

  useEffect(() => {
    if (!pendingPayment) return;
    setSecondsLeft(900);
    const timer = setInterval(() => {
      setSecondsLeft((s) => (s > 0 ? s - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [pendingPayment]);

  if (!pendingPayment) return null;

  const mins = String(Math.floor(secondsLeft / 60)).padStart(2, '0');
  const secs = String(secondsLeft % 60).padStart(2, '0');

  const methods = [
    { id: 'QRIS', name: 'QRIS (GoPay, OVO, Dana, ShopeePay)', desc: 'Verifikasi instan via penyedia pembayaran berizin' },
    { id: 'VA_BCA', name: 'Virtual Account BCA / Mandiri', desc: 'Transfer aman tanpa menyimpan data kartu' },
    { id: 'EWALLET', name: 'Dompet Digital Terhubung', desc: 'Pembayaran sekali ketuk' },
  ];

  return html`
    <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-xs flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-labelledby="payment-title">
      <div className="bg-white rounded-2xl max-w-md w-full shadow-halo-elevated overflow-hidden">
        <div className="bg-halo-primary text-white px-5 py-4 flex items-center justify-between">
          <div>
            <h3 id="payment-title" className="font-bold text-base">Pembayaran Layanan</h3>
            <p className="text-xs text-pink-100">Batas waktu bayar: <span className="font-mono font-bold">${mins}:${secs}</span></p>
          </div>
          <button
            disabled=${paymentSubmitting}
            onClick=${() => setPendingPayment(null)}
            className="w-8 h-8 rounded-full bg-white/15 hover:bg-white/25 flex items-center justify-center text-sm font-bold"
            aria-label="Tutup pembayaran"
          >
            ✕
          </button>
        </div>

        <div className="p-5 space-y-4">
          <div className="bg-gray-50 rounded-xl p-3.5 border border-gray-100 space-y-2 text-sm">
            <div className="flex justify-between gap-2">
              <span className="text-gray-600">${pendingPayment.title}</span>
              <span className="font-semibold text-gray-900 shrink-0">${formatRupiah(pendingPayment.amount)}</span>
            </div>
            <div className="flex justify-between text-xs text-gray-500">
              <span>Biaya Layanan Platform</span>
              <span>Rp0 (Gratis)</span>
            </div>
            <div className="border-t border-gray-200 pt-2 flex justify-between font-bold text-base">
              <span>Total Tagihan</span>
              <span className="text-halo-primary">${formatRupiah(pendingPayment.amount)}</span>
            </div>
          </div>

          <div className="space-y-2">
            <label className="block text-xs font-bold uppercase tracking-wider text-gray-500">
              Pilih Metode Pembayaran (Gateway Eksternal)
            </label>
            ${methods.map(
              (m) => html`
                <button
                  key=${m.id}
                  type="button"
                  onClick=${() => setSelectedMethod(m.id)}
                  className=${`w-full text-left p-3 rounded-xl border transition-all flex items-center justify-between ${
                    selectedMethod === m.id
                      ? 'border-halo-primary bg-halo-primarySoft/60'
                      : 'border-gray-200 hover:border-gray-300'
                  }`}
                >
                  <div>
                    <div className="text-sm font-semibold text-gray-900">${m.name}</div>
                    <div className="text-xs text-gray-500">${m.desc}</div>
                  </div>
                  <div className=${`w-4 h-4 rounded-full border-2 flex items-center justify-center ${
                    selectedMethod === m.id ? 'border-halo-primary' : 'border-gray-300'
                  }`}>
                    ${selectedMethod === m.id && html`<div className="w-2 h-2 rounded-full bg-halo-primary"></div>`}
                  </div>
                </button>
              `
            )}
          </div>

          <p className="text-[11px] text-gray-500 leading-relaxed">
            🔒 Sesuai standar keamanan (NFR-27), Halodoc tidak menyimpan nomor kartu atau CVV Anda. Transaksi tercatat langsung ke tabel pembayaran database.
          </p>

          <div className="flex gap-2.5 pt-1">
            <button
              disabled=${paymentSubmitting}
              onClick=${() => setPendingPayment(null)}
              className="flex-1 py-2.5 rounded-xl border border-gray-300 text-sm font-semibold text-gray-700 hover:bg-gray-50"
            >
              Batalkan
            </button>
            <button
              disabled=${paymentSubmitting}
              onClick=${() => completePayment(selectedMethod)}
              className="flex-1 py-2.5 rounded-xl bg-halo-primary hover:bg-halo-primaryHover disabled:opacity-60 text-white text-sm font-bold shadow-sm transition-colors"
            >
              ${paymentSubmitting ? 'Memproses...' : 'Bayar Sekarang'}
            </button>
          </div>
        </div>
      </div>
    </div>
  `;
}
