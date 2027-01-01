import React, { useState, useEffect, useCallback } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { api } from '../api/client.js';
import { useApp } from '../context/AppContext.js';
import { statusBadgeClass } from '../utils/format.js';
import { SearchIcon } from '../components/Icons.js';

export function ArticlesPage() {
  const { user, showToast } = useApp();
  const [articles, setArticles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('Semua');
  const [showAllStatuses, setShowAllStatuses] = useState(false);
  const [selectedArticle, setSelectedArticle] = useState(null);

  // Create/Edit article modal (Admin & Dokter only - UC11)
  const [showEditor, setShowEditor] = useState(false);
  const [editId, setEditId] = useState(null);
  const [judul, setJudul] = useState('');
  const [kat, setKat] = useState('Kesehatan Paru');
  const [isi, setIsi] = useState('');
  const [altText, setAltText] = useState('');
  const [artStatus, setArtStatus] = useState('draf');
  const [coverFile, setCoverFile] = useState(null);
  const [saving, setSaving] = useState(false);

  const canManage = user.peran === 'admin' || user.peran === 'dokter';
  const categories = ['Semua', 'Kesehatan Paru', 'Dermatitis & Eksim', 'Kesehatan Mental', 'Vaksin & Imunisasi', 'Gizi & Gaya Hidup'];

  const loadArticles = useCallback(async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams({
        q: query,
        category,
        all: String(canManage && showAllStatuses),
      }).toString();
      const res = await api.get(`/api/articles?${qs}`);
      setArticles(res.articles || []);
    } catch (err) {
      showToast(err.message || 'Gagal memuat artikel.', 'error');
    } finally {
      setLoading(false);
    }
  }, [query, category, canManage, showAllStatuses, showToast]);

  useEffect(() => {
    loadArticles();
  }, [loadArticles]);

  const openNewEditor = () => {
    setEditId(null);
    setJudul('');
    setKat('Kesehatan Paru');
    setIsi('');
    setAltText('');
    setArtStatus(user.peran === 'admin' ? 'terbit' : 'draf');
    setCoverFile(null);
    setShowEditor(true);
  };

  const openEditEditor = (art) => {
    setEditId(art.id);
    setJudul(art.title);
    setKat(art.category);
    setIsi(art.content.join('\n\n'));
    setAltText(art.altText);
    setArtStatus(art.status || 'draf');
    setCoverFile(null);
    setShowEditor(true);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = { judul, kategori: kat, isi, teks_alternatif: altText, status: artStatus };
      let targetId = editId;
      if (editId) {
        await api.put(`/api/articles/${editId}`, payload);
        showToast('Artikel diperbarui!');
      } else {
        const res = await api.post('/api/articles', payload);
        targetId = res.id_artikel;
        showToast(res.message);
      }
      if (coverFile && targetId) {
        const fd = new FormData();
        fd.append('file', coverFile);
        await api.upload(`/api/articles/${targetId}/cover`, fd);
        showToast('Gambar utama artikel diunggah (≤ 2 MB).');
      }
      setShowEditor(false);
      await loadArticles();
    } catch (err) {
      showToast(err.message || 'Gagal menyimpan artikel.', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleWorkflow = async (artId, action) => {
    let catatan_revisi = '';
    if (action === 'reject') {
      catatan_revisi = window.prompt('Masukkan catatan revisi untuk penulis (UC11):') || 'Perlu perbaikan akurasi medis.';
    }
    try {
      const res = await api.post(`/api/articles/${artId}/workflow`, { action, catatan_revisi });
      showToast(res.message);
      setSelectedArticle(null);
      await loadArticles();
    } catch (err) {
      showToast(err.message || 'Gagal memperbarui status editorial.', 'error');
    }
  };

  const handleDelete = async (artId) => {
    try {
      await api.del(`/api/articles/${artId}`);
      showToast('Artikel dihapus.');
      setSelectedArticle(null);
      await loadArticles();
    } catch (err) {
      showToast(err.message || 'Gagal menghapus artikel.', 'error');
    }
  };

  return html`
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-2xl font-extrabold text-gray-900">Artikel Kesehatan (UC10 & UC11)</h1>
          <p className="text-sm text-gray-600">Seluruh artikel terbit ditinjau medis oleh Admin Klinis (alur: draf → ditinjau → terbit → ditarik).</p>
        </div>
        ${canManage &&
        html`
          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex items-center gap-2 px-3 py-2 rounded-xl bg-white border border-gray-200 text-xs font-bold text-gray-700 cursor-pointer">
              <input type="checkbox" checked=${showAllStatuses} onChange=${(e) => setShowAllStatuses(e.target.checked)} className="accent-halo-primary" />
              Kelola Draf / Ditinjau / Ditarik
            </label>
            <button onClick=${openNewEditor} className="px-4 py-2.5 rounded-xl bg-halo-primary hover:bg-halo-primaryHover text-white text-xs font-bold shadow-sm">
              + Tulis Artikel Baru
            </button>
          </div>
        `}
      </div>

      <div className="relative">
        <${SearchIcon} className="w-5 h-5 text-gray-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
        <input
          type="text"
          value=${query}
          onChange=${(e) => setQuery(e.target.value)}
          placeholder="Cari topik kesehatan, gejala, atau tips..."
          className="w-full pl-11 pr-4 py-2.5 rounded-xl bg-white border border-gray-200 text-sm focus:outline-none focus:ring-2 focus:ring-halo-primary"
        />
      </div>

      <div className="flex gap-2 overflow-x-auto no-scrollbar pb-1">
        ${categories.map(
          (cat) => html`
            <button
              key=${cat}
              onClick=${() => setCategory(cat)}
              className=${`px-4 py-1.5 rounded-full text-xs font-bold border whitespace-nowrap ${
                category === cat ? 'border-halo-primary bg-halo-primarySoft text-halo-primary' : 'border-gray-200 bg-white text-gray-700'
              }`}
            >
              ${cat}
            </button>
          `
        )}
      </div>

      ${loading
        ? html`<div className="py-12 text-center text-sm text-gray-500">Memuat artikel kesehatan...</div>`
        : articles.length === 0
        ? html`<div className="bg-white rounded-2xl p-10 text-center border border-gray-200 text-sm text-gray-500">Tidak ada artikel yang cocok dengan pencarian Anda.</div>`
        : html`
            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              ${articles.map(
                (art) => html`
                  <article key=${art.id} className="bg-white rounded-2xl p-5 border border-gray-200 shadow-halo-card flex flex-col justify-between gap-4">
                    <div className="space-y-2.5">
                      ${art.imageUrl &&
                      html`<img src=${art.imageUrl} alt=${art.altText} className="w-full h-40 object-cover rounded-xl border border-gray-100" />`}
                      <div className="flex items-center justify-between text-xs gap-2">
                        <span className="font-bold text-halo-primary">${art.category}</span>
                        <div className="flex items-center gap-2">
                          ${canManage &&
                          html`<span className=${`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${statusBadgeClass(art.status)}`}>${art.status} • v${art.versi}</span>`}
                          <span className="text-gray-400">${art.readMinutes} mnt baca • ${art.publishedAt || 'Belum terbit'}</span>
                        </div>
                      </div>
                      <h2 className="font-extrabold text-base text-gray-900">${art.title}</h2>
                      <p className="text-sm text-gray-600">${art.summary}</p>
                    </div>
                    <div className="flex flex-wrap items-center justify-between pt-3 border-t border-gray-100 gap-2">
                      <div className="text-xs text-gray-500">
                        Penulis: <span className="font-semibold text-gray-800">${art.author}</span>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        ${canManage && art.status === 'draf' &&
                        html`<button onClick=${() => handleWorkflow(art.id, 'submit')} className="px-2.5 py-1.5 rounded-lg bg-blue-600 text-white text-xs font-bold">Ajukan Tinjauan</button>`}
                        ${user.peran === 'admin' && art.status === 'ditinjau' &&
                        html`
                          <button onClick=${() => handleWorkflow(art.id, 'approve')} className="px-2.5 py-1.5 rounded-lg bg-halo-emerald text-white text-xs font-bold">✓ Terbitkan</button>
                          <button onClick=${() => handleWorkflow(art.id, 'reject')} className="px-2.5 py-1.5 rounded-lg border border-amber-300 text-amber-800 text-xs font-bold">Revisi</button>
                        `}
                        ${user.peran === 'admin' && art.status === 'terbit' &&
                        html`<button onClick=${() => handleWorkflow(art.id, 'withdraw')} className="px-2.5 py-1.5 rounded-lg border border-red-200 text-red-700 text-xs font-bold">Tarik</button>`}
                        ${canManage &&
                        html`<button onClick=${() => openEditEditor(art)} className="px-3 py-1.5 rounded-lg border border-gray-200 text-gray-700 text-xs font-bold hover:bg-gray-50">Edit</button>`}
                        <button onClick=${() => setSelectedArticle(art)} className="px-4 py-1.5 rounded-lg bg-halo-primarySoft text-halo-primary font-bold text-xs hover:bg-pink-100">
                          Baca
                        </button>
                      </div>
                    </div>
                  </article>
                `
              )}
            </div>
          `}

      ${selectedArticle &&
      html`
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="bg-white rounded-2xl max-w-2xl w-full max-h-[85vh] overflow-y-auto p-6 space-y-4 shadow-halo-elevated">
            <div className="flex justify-between items-start gap-4">
              <div>
                <span className="text-xs font-bold text-halo-primary">${selectedArticle.category}</span>
                <h2 className="text-xl font-extrabold text-gray-900 mt-1">${selectedArticle.title}</h2>
              </div>
              <button onClick=${() => setSelectedArticle(null)} className="text-gray-400 hover:text-gray-700 font-bold text-lg">✕</button>
            </div>
            ${selectedArticle.imageUrl &&
            html`<img src=${selectedArticle.imageUrl} alt=${selectedArticle.altText} className="w-full max-h-64 object-cover rounded-xl" />`}
            <div className="text-xs text-gray-500 bg-gray-50 p-3 rounded-xl flex flex-wrap gap-3">
              <span>Penulis: <strong>${selectedArticle.author}</strong></span>
              <span>•</span>
              <span>Peninjau Medis: <strong>${selectedArticle.reviewer}</strong></span>
              <span>•</span>
              <span>Terbit: ${selectedArticle.publishedAt || '-'} (v${selectedArticle.versi} • ${selectedArticle.status})</span>
            </div>
            <div className="space-y-3 text-sm text-gray-700 leading-relaxed">
              ${selectedArticle.content.map((p, i) => html`<p key=${i}>${p}</p>`)}
            </div>
            <div className="flex items-center justify-between pt-3 border-t border-gray-100 text-[11px] text-gray-400">
              <span>Alt-text WCAG (UI-05): "${selectedArticle.altText}"</span>
              ${user.peran === 'admin' &&
              html`
                <button onClick=${() => handleDelete(selectedArticle.id)} className="px-3 py-1 rounded-lg bg-red-50 text-red-700 font-bold">
                  Hapus Artikel
                </button>
              `}
            </div>
          </div>
        </div>
      `}

      ${showEditor &&
      html`
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <form onSubmit=${handleSave} className="bg-white rounded-2xl max-w-xl w-full p-6 space-y-4 shadow-halo-elevated max-h-[90vh] overflow-y-auto">
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-base text-gray-900">${editId ? 'Edit Artikel' : 'Susun Artikel Kesehatan (UC11)'}</h3>
              <button type="button" onClick=${() => setShowEditor(false)} className="font-bold text-gray-400">✕</button>
            </div>
            <div>
              <label className="block text-xs font-bold text-gray-700 mb-1">Judul Artikel</label>
              <input type="text" required minLength="5" value=${judul} onChange=${(e) => setJudul(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-sm" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-bold text-gray-700 mb-1">Kategori</label>
                <select value=${kat} onChange=${(e) => setKat(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs">
                  ${categories.filter((c) => c !== 'Semua').map((c) => html`<option key=${c} value=${c}>${c}</option>`)}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold text-gray-700 mb-1">Status Awal (Alur Editorial)</label>
                <select value=${artStatus} onChange=${(e) => setArtStatus(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs">
                  <option value="draf">Draf</option>
                  <option value="ditinjau">Ajukan Peninjauan Medis (ditinjau)</option>
                  ${user.peran === 'admin' && html`<option value="terbit">Terbitkan Langsung (terbit)</option>`}
                </select>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-bold text-gray-700 mb-1">Gambar Utama (JPEG/PNG ≤ 2 MB • FR-10.1)</label>
                <input type="file" accept="image/jpeg,image/png" onChange=${(e) => setCoverFile(e.target.files?.[0] || null)} className="w-full border border-gray-300 rounded-xl px-2 py-1.5 text-xs" />
              </div>
              <div>
                <label className="block text-xs font-bold text-gray-700 mb-1">Teks Alternatif Media (Wajib • UI-05)</label>
                <input type="text" required minLength="3" value=${altText} onChange=${(e) => setAltText(e.target.value)} placeholder="Deskripsi gambar untuk pembaca layar" className="w-full border border-gray-300 rounded-xl px-3 py-2 text-xs" />
              </div>
            </div>
            <div>
              <label className="block text-xs font-bold text-gray-700 mb-1">Isi Artikel (pisahkan paragraf dengan baris kosong)</label>
              <textarea required minLength="20" rows="6" value=${isi} onChange=${(e) => setIsi(e.target.value)} className="w-full border border-gray-300 rounded-xl px-3 py-2 text-sm"></textarea>
            </div>
            <div className="flex gap-2">
              <button type="button" onClick=${() => setShowEditor(false)} className="flex-1 py-2.5 rounded-xl border border-gray-300 text-xs font-bold">Batal</button>
              <button disabled=${saving} type="submit" className="flex-1 py-2.5 rounded-xl bg-halo-primary text-white text-xs font-bold">
                ${saving ? 'Menyimpan...' : 'Simpan Artikel'}
              </button>
            </div>
          </form>
        </div>
      `}
    </div>
  `;
}
