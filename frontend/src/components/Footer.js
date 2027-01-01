import { html } from '../utils/html.js';
import { useApp } from '../context/AppContext.js';
import { HalodocLogo } from './Icons.js';

export function Footer() {
  const { navigate, user } = useApp();

  return html`
    <footer className="bg-white border-t border-gray-200 mt-16 pb-20 lg:pb-10">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-10">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-8">
          <div className="md:col-span-2 space-y-3">
            <${HalodocLogo} />
            <p className="text-sm text-gray-600 max-w-md leading-relaxed">
              Platform telemedisin & layanan kesehatan digital terpadu Halodoc MMIS (Multimedia Information System). Menghubungkan pasien, dokter berlisensi, apotek mitra, dan laboratorium klinik secara aman dengan database terintegrasi.
            </p>
            <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-halo-tintMint border border-teal-100 text-xs text-teal-900 font-medium">
              <span>✓</span> Referensi Kepatuhan: UU PDP No. 27/2022 & Permenkes Rekam Medis No. 24/2022
            </div>
          </div>

          <div>
            <h4 className="font-bold text-sm text-gray-900 mb-3">Layanan Utama</h4>
            <ul className="space-y-2 text-sm text-gray-600">
              <li><button onClick=${() => navigate('predictions')} className="hover:text-halo-primary font-semibold text-halo-primary">✨ Prediksi Kesehatan AI</button></li>
              <li><button onClick=${() => navigate('doctors')} className="hover:text-halo-primary">Chat dengan Dokter</button></li>
              <li><button onClick=${() => navigate('pharmacy')} className="hover:text-halo-primary">Toko Kesehatan & Tebus Resep</button></li>
              <li><button onClick=${() => navigate('homecare')} className="hover:text-halo-primary">Homecare, Vaksin & Lab</button></li>
              <li><button onClick=${() => navigate('articles')} className="hover:text-halo-primary">Artikel Kesehatan</button></li>
            </ul>
          </div>

          <div>
            <h4 className="font-bold text-sm text-gray-900 mb-3">Akun & Portal</h4>
            <ul className="space-y-2 text-sm text-gray-600">
              ${user.peran === 'pasien'
                ? html`
                    <li><button onClick=${() => navigate('dashboard')} className="hover:text-halo-primary">Profil, BMI & Visualisasi Data</button></li>
                    <li><button onClick=${() => navigate('dashboard')} className="hover:text-halo-primary">Rekam Medis Elektronik (RME)</button></li>
                    <li><button onClick=${() => navigate('dashboard')} className="hover:text-halo-primary">Riwayat Transaksi</button></li>
                  `
                : html`
                    <li><button onClick=${() => navigate('dashboard')} className="hover:text-halo-primary">Profil & Visualisasi Data</button></li>
                    <li><button onClick=${() => navigate('portal')} className="hover:text-halo-primary">Portal ${user.peran.toUpperCase()}</button></li>
                  `}
            </ul>
          </div>
        </div>

        <div className="mt-8 pt-6 border-t border-gray-100 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs text-gray-500">
          <p>© 2026 Halodoc MMIS Full-Stack Application — Terintegrasi Database Relasional MMIS.</p>
          <p className="text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-md border border-emerald-200 font-semibold">
            🔒 Sesi Terenkripsi • RBAC Aktif (${user.peran})
          </p>
        </div>
      </div>
    </footer>
  `;
}
