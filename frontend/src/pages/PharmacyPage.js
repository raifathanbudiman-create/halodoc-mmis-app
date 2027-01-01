import React, { useState, useEffect, useCallback } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { api } from '../api/client.js';
import { useApp } from '../context/AppContext.js';
import { formatRupiah } from '../utils/format.js';
import { SearchIcon } from '../components/Icons.js';

export function PharmacyPage() {
  const { user, globalSearch, addToCart, showToast, navigate } = useApp();

  const [categories, setCategories] = useState([]);
  const [products, setProducts] = useState([]);
  const [rxCount, setRxCount] = useState(0);
  const [loading, setLoading] = useState(true);

  const [query, setQuery] = useState(globalSearch || '');
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [selectedTag, setSelectedTag] = useState('Semua');
  const [detailProduct, setDetailProduct] = useState(null);
  const [showUploadRx, setShowUploadRx] = useState(false);
  const [rxFile, setRxFile] = useState(null);
  const [rxNotes, setRxNotes] = useState('');
  const [uploadingRx, setUploadingRx] = useState(false);
  const [expandedCat, setExpandedCat] = useState('weight');

  const tags = ['Semua', 'Serba di bawah 20rb', 'Pasti Murah', 'Diet GLP-1'];

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams({ q: query, category: selectedCategory, tag: selectedTag }).toString();
      const [pRes, rRes] = await Promise.all([
        api.get(`/api/pharmacy/products?${qs}`),
        api.get('/api/prescriptions'),
      ]);
      setCategories(pRes.categories || []);
      setProducts(pRes.products || []);
      setRxCount((rRes.prescriptions || []).length);
    } catch (err) {
      showToast(err.message || 'Gagal memuat katalog apotek.', 'error');
    } finally {
      setLoading(false);
    }
  }, [query, selectedCategory, selectedTag, showToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleUploadPhysicalRx = async (e) => {
    e.preventDefault();
    if (!rxFile) {
      showToast('Pilih berkas foto/PDF resep terlebih dahulu (IO-02).', 'error');
      return;
    }
    setUploadingRx(true);
    try {
      const fd = new FormData();
      fd.append('file', rxFile);
      fd.append('notes', rxNotes);
      const res = await api.upload('/api/prescriptions/upload', fd);
      showToast(res.message);
      setShowUploadRx(false);
      setRxFile(null);
      setRxNotes('');
      await loadData();
    } catch (err) {
      showToast(err.message || 'Gagal mengunggah resep fisik.', 'error');
    } finally {
      setUploadingRx(false);
    }
  };

  return html`
    <div className="pb-10 space-y-8">
      <!-- Deep Plum Header -->
      <section className="bg-halo-plum text-white pt-6 pb-12 px-4 sm:px-6">
        <div className="max-w-7xl mx-auto space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h1 className="text-2xl font-extrabold">Toko Kesehatan</h1>
              <p className="text-xs sm:text-sm text-purple-200">Obat asli dari apotek mitra resmi • Stok & resep terhubung ke database</p>
            </div>
            <div className="flex items-center gap-2">
              ${user.peran === 'pasien' &&
              html`
                <button onClick=${() => setShowUploadRx(true)} className="px-4 py-2 rounded-full bg-halo-primary hover:bg-halo-primaryHover text-white text-xs font-bold shadow-sm transition-colors flex items-center gap-1.5">
                  <span>📄</span> Tebus Resep Fisik
                </button>
              `}
              <button onClick=${() => navigate(user.peran === 'pasien' ? 'dashboard' : 'portal')} className="px-3.5 py-2 rounded-full bg-white/15 hover:bg-white/25 text-white text-xs font-semibold">
                Resep (${rxCount})
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- Overlapping Search Bar -->
      <div className="max-w-7xl mx-auto px-4 sm:px-6 -mt-8">
        <div className="bg-white rounded-2xl shadow-halo-elevated p-2 flex items-center gap-2 border border-gray-100">
          <${SearchIcon} className="w-5 h-5 text-gray-400 ml-3 shrink-0" />
          <input
            type="text"
            value=${query}
            onChange=${(e) => setQuery(e.target.value)}
            placeholder="Contoh: Sangobion, Paracetamol, atau Vitamin..."
            className="w-full py-2.5 pr-4 text-sm focus:outline-none"
          />
          ${query &&
          html`<button onClick=${() => setQuery('')} className="px-3 text-xs font-bold text-gray-400 hover:text-gray-700">Reset</button>`}
        </div>
      </div>

      <!-- Categories -->
      <section className="max-w-7xl mx-auto px-4 sm:px-6 space-y-4">
        <h2 className="text-lg font-extrabold text-gray-900">Belanja sesuai Kategori</h2>
        <div className="flex gap-2.5 overflow-x-auto no-scrollbar pb-1">
          ${categories.map(
            (cat) => html`
              <button
                key=${cat.id}
                onClick=${() => setSelectedCategory(cat.id)}
                className=${`px-4 py-2 rounded-xl text-xs font-bold whitespace-nowrap border transition-colors ${
                  selectedCategory === cat.id ? 'border-halo-plum bg-purple-50 text-halo-plum' : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50'
                }`}
              >
                ${cat.name}
              </button>
            `
          )}
        </div>
      </section>

      <!-- Produk Pilihan -->
      <section className="bg-[#EBF0FA] py-8 px-4 sm:px-6">
        <div className="max-w-7xl mx-auto space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <h2 className="text-lg font-extrabold text-[#1E3A8A]">% Produk Pilihan</h2>
            <div className="flex gap-2 overflow-x-auto no-scrollbar">
              ${tags.map(
                (tag) => html`
                  <button
                    key=${tag}
                    onClick=${() => setSelectedTag(tag)}
                    className=${`px-3.5 py-1.5 rounded-lg text-xs font-bold whitespace-nowrap border transition-colors ${
                      selectedTag === tag ? 'border-halo-primary bg-halo-primarySoft text-halo-primary' : 'border-transparent bg-white text-gray-700 hover:bg-gray-50'
                    }`}
                  >
                    ${tag}
                  </button>
                `
              )}
            </div>
          </div>

          ${loading
            ? html`<div className="py-12 text-center text-sm text-gray-500">Memuat produk farmasi...</div>`
            : products.length === 0
            ? html`<div className="bg-white rounded-2xl p-10 text-center text-sm text-gray-500">Produk tidak ditemukan.</div>`
            : html`
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                  ${products.map(
                    (prod) => html`
                      <div key=${prod.id} className="bg-white rounded-2xl p-4 shadow-halo-card flex flex-col justify-between gap-3 hover:shadow-halo-elevated transition-shadow">
                        <div className="cursor-pointer" onClick=${() => setDetailProduct(prod)}>
                          <div className="h-32 rounded-xl bg-gray-50 flex items-center justify-center relative mb-3">
                            <div className="w-14 h-20 rounded-xl shadow-sm flex items-center justify-center text-white font-bold text-xs" style=${{ backgroundColor: prod.color }}>
                              ${prod.requiresPrescription ? 'Rx' : 'OTC'}
                            </div>
                            ${prod.badge &&
                            html`<span className="absolute bottom-2 left-2 px-2 py-0.5 rounded-md bg-halo-primary text-white text-[10px] font-bold">${prod.badge}</span>`}
                          </div>
                          <h3 className="font-bold text-sm text-gray-900 line-clamp-2 min-h-[40px]">${prod.name}</h3>
                          <p className=${`text-xs mt-0.5 ${prod.stock === 0 ? 'text-red-600 font-bold' : 'text-gray-500'}`}>
                            ${prod.unit} • ${prod.stock === 0 ? 'Stok Habis' : `Stok ${prod.stock}`}
                          </p>
                        </div>

                        <div className="space-y-2.5">
                          <div>
                            <div className="text-[11px] text-gray-400 line-through">${formatRupiah(prod.originalPrice)}</div>
                            <div className="font-extrabold text-sm text-gray-900">${formatRupiah(prod.price)}</div>
                          </div>
                          <div className="flex gap-1.5">
                            <button onClick=${() => setDetailProduct(prod)} className="px-2.5 py-1.5 rounded-lg border border-gray-200 text-gray-700 hover:bg-gray-50 text-xs font-semibold">
                              Detail
                            </button>
                            ${user.peran === 'pasien' &&
                            html`
                              <button
                                disabled=${prod.stock <= 0}
                                onClick=${() => addToCart(prod)}
                                className="flex-1 py-1.5 rounded-lg border border-halo-primary text-halo-primary hover:bg-halo-primarySoft disabled:opacity-40 text-xs font-bold transition-colors"
                              >
                                ${prod.stock <= 0 ? 'Habis' : 'Tambah +'}
                              </button>
                            `}
                          </div>
                        </div>
                      </div>
                    `
                  )}
                </div>
              `}
        </div>
      </section>

      <!-- Sub-Category Accordion -->
      <section className="max-w-7xl mx-auto px-4 sm:px-6 space-y-3">
        <h2 className="text-lg font-extrabold text-gray-900">Jelajahi Sub-Kategori Farmasi</h2>
        <div className="bg-white rounded-2xl border border-gray-200 divide-y divide-gray-100">
          ${categories.filter((c) => c.sub.length > 0).map(
            (cat) => html`
              <div key=${cat.id} className="p-4">
                <button onClick=${() => setExpandedCat(expandedCat === cat.id ? '' : cat.id)} className="w-full flex items-center justify-between text-left font-bold text-sm text-gray-900">
                  <span>${cat.name}</span>
                  <span>${expandedCat === cat.id ? '▲' : '▼'}</span>
                </button>
                ${expandedCat === cat.id &&
                html`
                  <div className="mt-3 flex flex-wrap gap-2">
                    ${cat.sub.map(
                      (sub) => html`
                        <button key=${sub} onClick=${() => setSelectedCategory(cat.id)} className="px-3 py-1.5 rounded-full bg-halo-tintBlue text-[#1E3A8A] text-xs font-semibold hover:bg-blue-100">
                          ${sub}
                        </button>
                      `
                    )}
                  </div>
                `}
              </div>
            `
          )}
        </div>
      </section>

      <!-- Product Detail Modal -->
      ${detailProduct &&
      html`
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="bg-white rounded-2xl max-w-md w-full p-5 space-y-4 shadow-halo-elevated">
            <div className="flex justify-between items-start">
              <div>
                <span className="text-[11px] font-bold text-halo-primary uppercase">${detailProduct.unit}</span>
                <h3 className="font-extrabold text-lg text-gray-900">${detailProduct.name}</h3>
              </div>
              <button onClick=${() => setDetailProduct(null)} className="text-gray-400 hover:text-gray-700 font-bold">✕</button>
            </div>
            <p className="text-sm text-gray-600 leading-relaxed">${detailProduct.description}</p>
            ${detailProduct.requiresPrescription &&
            html`<div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">⚠️ Obat keras: Pembelian membutuhkan verifikasi resep dokter atau resep fisik terunggah (UC06).</div>`}
            <div className="flex items-center justify-between pt-3 border-t border-gray-100">
              <div className="font-extrabold text-lg text-gray-900">${formatRupiah(detailProduct.price)}</div>
              ${user.peran === 'pasien' &&
              html`
                <button
                  disabled=${detailProduct.stock <= 0}
                  onClick=${() => {
                    addToCart(detailProduct);
                    setDetailProduct(null);
                  }}
                  className="px-5 py-2.5 rounded-xl bg-halo-primary hover:bg-halo-primaryHover disabled:opacity-40 text-white font-bold text-xs"
                >
                  Tambah ke Keranjang
                </button>
              `}
            </div>
          </div>
        </div>
      `}

      <!-- Upload Physical Prescription Modal -->
      ${showUploadRx &&
      html`
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <form onSubmit=${handleUploadPhysicalRx} className="bg-white rounded-2xl max-w-md w-full p-5 space-y-4 shadow-halo-elevated">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-base text-gray-900">Unggah Foto Resep Fisik (UC06)</h3>
              <button type="button" onClick=${() => setShowUploadRx(false)} className="text-gray-400 hover:text-gray-700 font-bold">✕</button>
            </div>
            <p className="text-xs text-gray-600">
              Format valid: JPEG, PNG, HEIC, atau PDF (maks. 20 MB). Resep akan tersimpan ke tabel resep & masuk antrean verifikasi Apoteker Mitra.
            </p>
            <div>
              <label className="block text-xs font-bold text-gray-700 mb-1">Pilih Berkas Resep</label>
              <input type="file" accept="image/*,.pdf" required onChange=${(e) => setRxFile(e.target.files?.[0] || null)} className="w-full text-xs border border-gray-300 rounded-xl p-2" />
            </div>
            <div>
              <label className="block text-xs font-bold text-gray-700 mb-1">Catatan Obat / Apotek (Opsional)</label>
              <input type="text" value=${rxNotes} onChange=${(e) => setRxNotes(e.target.value)} placeholder="Mis. Obat antibiotik sesuai resep dokter RS" className="w-full text-xs border border-gray-300 rounded-xl px-3 py-2" />
            </div>
            <div className="flex gap-2">
              <button type="button" onClick=${() => setShowUploadRx(false)} className="flex-1 py-2.5 rounded-xl border border-gray-300 text-xs font-bold">Batal</button>
              <button disabled=${uploadingRx} type="submit" className="flex-1 py-2.5 rounded-xl bg-halo-primary text-white text-xs font-bold">
                ${uploadingRx ? 'Mengunggah...' : 'Kirim ke Apoteker'}
              </button>
            </div>
          </form>
        </div>
      `}
    </div>
  `;
}
