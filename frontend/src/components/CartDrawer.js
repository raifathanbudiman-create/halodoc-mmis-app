import React, { useState, useEffect } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { api } from '../api/client.js';
import { useApp } from '../context/AppContext.js';
import { formatRupiah } from '../utils/format.js';

export function CartDrawer() {
  const {
    user,
    cart,
    isCartOpen,
    setIsCartOpen,
    updateCartQty,
    activeAddress,
    requestPayment,
    showToast,
  } = useApp();

  const [useCoins, setUseCoins] = useState(false);
  const [mitras, setMitras] = useState([]);
  const [selectedMitra, setSelectedMitra] = useState('');
  const [prescriptions, setPrescriptions] = useState([]);
  const [selectedRx, setSelectedRx] = useState('');

  useEffect(() => {
    if (!isCartOpen) return;
    (async () => {
      try {
        const [mRes, rxRes] = await Promise.all([
          api.get('/api/pharmacy/mitra'),
          api.get('/api/prescriptions'),
        ]);
        const mList = mRes.mitras || [];
        setMitras(mList);
        if (mList.length > 0 && !selectedMitra) setSelectedMitra(mList[0].id_mitra);
        setPrescriptions((rxRes.prescriptions || []).filter((r) => !r.expired && r.status !== 'kedaluwarsa'));
      } catch {
        // ignore if empty
      }
    })();
  }, [isCartOpen, selectedMitra]);

  if (!isCartOpen) return null;

  const halocoins = user.pasien?.halocoins || 0;
  const subtotal = cart.reduce((s, item) => s + item.price * item.qty, 0);
  const shipping = cart.length > 0 ? 10000 : 0;
  const coinDiscount = useCoins ? Math.min(halocoins, subtotal) : 0;
  const total = Math.max(1000, subtotal + shipping - coinDiscount);
  const activeMitraObj = mitras.find((m) => m.id_mitra === selectedMitra);

  const handleCheckout = () => {
    if (cart.length === 0) return;
    if (!activeAddress) {
      showToast('Tambahkan alamat pengiriman di menu Profil -> Pengaturan terlebih dahulu.', 'error');
      return;
    }
    requestPayment({
      type: 'Obat',
      title: `Pesanan Toko Kesehatan (${cart.reduce((s, i) => s + i.qty, 0)} item • ${activeMitraObj?.nama_mitra || 'Apotek Mitra'})`,
      amount: total,
      meta: {
        items: cart,
        id_alamat: activeAddress.id_alamat,
        id_mitra: selectedMitra || null,
        id_resep: selectedRx || null,
        use_coins: useCoins,
      },
    });
  };

  return html`
    <div className="fixed inset-0 z-50 bg-black/40 flex justify-end" role="dialog" aria-modal="true" aria-label="Keranjang Toko Kesehatan">
      <div className="bg-white w-full max-w-md h-full flex flex-col shadow-halo-elevated">
        <div className="px-5 py-4 border-b border-gray-200 flex items-center justify-between">
          <div>
            <h3 className="font-bold text-lg text-gray-900">Keranjang Belanja</h3>
            <p className="text-xs text-gray-500">
              Dikirim ke: <span className="font-semibold text-gray-800">${activeAddress ? activeAddress.label : 'Belum ada alamat'}</span>
            </p>
          </div>
          <button
            onClick=${() => setIsCartOpen(false)}
            className="w-8 h-8 rounded-full hover:bg-gray-100 flex items-center justify-center text-gray-600"
            aria-label="Tutup keranjang"
          >
            ✕
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-3">
          ${cart.length === 0
            ? html`
                <div className="text-center py-16 space-y-3">
                  <div className="w-16 h-16 rounded-full bg-halo-primarySoft text-halo-primary mx-auto flex items-center justify-center text-2xl">🛒</div>
                  <h4 className="font-bold text-gray-800">Keranjang masih kosong</h4>
                  <p className="text-sm text-gray-500">Tambahkan obat atau suplemen dari Toko Kesehatan untuk mulai memesan.</p>
                </div>
              `
            : cart.map(
                (item) => html`
                  <div key=${item.id} className="p-3.5 rounded-xl border border-gray-200 flex items-center justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="text-sm font-semibold text-gray-900 truncate">${item.name}</div>
                      <div className="text-xs text-gray-500">${item.unit} • ${formatRupiah(item.price)}</div>
                    </div>
                    <div className="flex items-center gap-2">
                      <button onClick=${() => updateCartQty(item.id, -1)} className="w-7 h-7 rounded-lg border border-gray-300 hover:bg-gray-100 font-bold text-sm" aria-label="Kurangi jumlah">−</button>
                      <span className="w-6 text-center text-sm font-bold">${item.qty}</span>
                      <button onClick=${() => updateCartQty(item.id, 1)} className="w-7 h-7 rounded-lg border border-halo-primary text-halo-primary hover:bg-halo-primarySoft font-bold text-sm" aria-label="Tambah jumlah">+</button>
                    </div>
                  </div>
                `
              )}
        </div>

        ${cart.length > 0 &&
        html`
          <div className="p-5 border-t border-gray-200 bg-gray-50 space-y-3">
            <!-- FR-07.1 Partner Pharmacy Selector -->
            ${mitras.length > 0 &&
            html`
              <div>
                <label className="block text-[11px] font-bold text-gray-700 mb-1">Pilih Apotek Mitra (FR-07.1)</label>
                <select value=${selectedMitra} onChange=${(e) => setSelectedMitra(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-gray-300 bg-white text-xs">
                  ${mitras.map(
                    (m) => html`<option key=${m.id_mitra} value=${m.id_mitra}>${m.nama_mitra} (~${m.jarak_estimasi_km} km • ETA ${m.eta_menit} mnt)</option>`
                  )}
                </select>
              </div>
            `}

            <!-- Optional Prescription Attachment (UC07) -->
            ${prescriptions.length > 0 &&
            html`
              <div>
                <label className="block text-[11px] font-bold text-gray-700 mb-1">Tautkan Resep Aktif (Opsional / Wajib untuk Obat Keras)</label>
                <select value=${selectedRx} onChange=${(e) => setSelectedRx(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-gray-300 bg-white text-xs">
                  <option value="">Otomatis / Tanpa Resep Khusus</option>
                  ${prescriptions.map(
                    (rx) => html`<option key=${rx.id_resep} value=${rx.id_resep}>${rx.kode_verifikasi} — ${rx.nama_dokter} (s.d. ${rx.berlaku_hingga})</option>`
                  )}
                </select>
              </div>
            `}

            <label className="flex items-center justify-between p-2.5 rounded-xl bg-white border border-pink-200 cursor-pointer">
              <div className="text-xs">
                <span className="font-bold text-halo-primary">Gunakan Halocoins</span>
                <span className="text-gray-500 ml-1">(Saldo: ${formatRupiah(halocoins)})</span>
              </div>
              <input
                type="checkbox"
                checked=${useCoins}
                disabled=${halocoins <= 0}
                onChange=${(e) => setUseCoins(e.target.checked)}
                className="accent-halo-primary w-4 h-4"
              />
            </label>

            <div className="space-y-1.5 text-xs text-gray-600">
              <div className="flex justify-between">
                <span>Subtotal Produk</span>
                <span>${formatRupiah(subtotal)}</span>
              </div>
              <div className="flex justify-between">
                <span>Pengiriman Instan (${activeMitraObj ? `~${activeMitraObj.eta_menit} mnt` : 'Apotek Mitra'})</span>
                <span>${formatRupiah(shipping)}</span>
              </div>
              ${coinDiscount > 0 &&
              html`
                <div className="flex justify-between text-halo-emerald font-semibold">
                  <span>Potongan Halocoins</span>
                  <span>-${formatRupiah(coinDiscount)}</span>
                </div>
              `}
              <div className="flex justify-between text-base font-bold text-gray-900 pt-1.5 border-t border-gray-200">
                <span>Total Bayar</span>
                <span className="text-halo-primary">${formatRupiah(total)}</span>
              </div>
            </div>

            <button
              onClick=${handleCheckout}
              className="w-full py-3 rounded-xl bg-halo-primary hover:bg-halo-primaryHover text-white font-bold text-sm shadow-sm transition-colors"
            >
              Lanjut ke Pembayaran
            </button>
          </div>
        `}
      </div>
    </div>
  `;
}
