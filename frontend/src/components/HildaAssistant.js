import React, { useState } from 'https://esm.sh/react@18.3.1';
import { html } from '../utils/html.js';
import { useApp } from '../context/AppContext.js';
import { api } from '../api/client.js';

export function HildaAssistant() {
  const { navigate } = useApp();
  const [open, setOpen] = useState(false);
  const [showTip, setShowTip] = useState(true);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState([
    {
      sender: 'bot',
      text: 'Halo! Saya HILDA, asisten navigasi Halodoc. Ceritakan kebutuhanmu (mis. "cari dokter kulit", "vaksin flu", atau "obat demam") dan saya akan arahkan ke layanan yang tepat.',
    },
  ]);

  const handleSend = async (e) => {
    e.preventDefault();
    const q = input.trim();
    if (!q || loading) return;

    setMessages((prev) => [...prev, { sender: 'user', text: q }]);
    setInput('');
    setLoading(true);
    try {
      const res = await api.post('/api/hilda/ask', { question: q });
      setMessages((prev) => [
        ...prev,
        {
          sender: 'bot',
          text: res.reply,
          action: res.action,
          isEmergency: res.is_emergency,
        },
      ]);
    } catch {
      setMessages((prev) => [
        ...prev,
        { sender: 'bot', text: 'Maaf, HILDA sedang mengalami gangguan koneksi. Silakan coba lagi.' },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return html`
    <div className="fixed bottom-20 lg:bottom-6 right-4 sm:right-6 z-40 flex flex-col items-end gap-2">
      ${open &&
      html`
        <div className="w-80 sm:w-96 bg-white rounded-2xl shadow-halo-elevated border border-purple-100 overflow-hidden mb-1">
          <div className="bg-hilda-gradient text-white px-4 py-3 flex items-center justify-between">
            <div>
              <div className="font-bold text-sm">HILDA • Asisten Halodoc</div>
              <div className="text-[11px] text-purple-100">Bukan pengganti diagnosis dokter</div>
            </div>
            <button onClick=${() => setOpen(false)} className="text-white/80 hover:text-white text-sm font-bold" aria-label="Tutup HILDA">✕</button>
          </div>

          <div className="h-64 overflow-y-auto p-3.5 space-y-2.5 bg-gray-50">
            ${messages.map(
              (m, idx) => html`
                <div key=${idx} className=${`flex flex-col ${m.sender === 'user' ? 'items-end' : 'items-start'}`}>
                  <div
                    className=${`max-w-[85%] rounded-2xl px-3 py-2 text-xs leading-relaxed ${
                      m.sender === 'user'
                        ? 'bg-halo-primary text-white rounded-br-xs'
                        : m.isEmergency
                        ? 'bg-red-50 text-red-900 border border-red-300 font-semibold'
                        : 'bg-white text-gray-800 border border-gray-200 rounded-bl-xs'
                    }`}
                  >
                    ${m.text}
                  </div>
                  ${m.action &&
                  html`
                    <button
                      onClick=${() => {
                        navigate(m.action.page);
                        setOpen(false);
                      }}
                      className="mt-1.5 text-xs font-bold text-halo-primary bg-halo-primarySoft px-3 py-1 rounded-full hover:bg-pink-100"
                    >
                      ${m.action.label} →
                    </button>
                  `}
                </div>
              `
            )}
          </div>

          <form onSubmit=${handleSend} className="p-2.5 bg-white border-t border-gray-100 flex gap-2">
            <input
              type="text"
              value=${input}
              onChange=${(e) => setInput(e.target.value)}
              placeholder="Tanya HILDA..."
              className="flex-1 text-xs px-3 py-2 rounded-xl bg-gray-100 focus:outline-none focus:ring-2 focus:ring-purple-400"
            />
            <button disabled=${loading} type="submit" className="px-3 py-2 rounded-xl bg-hilda-gradient text-white text-xs font-bold disabled:opacity-60">
              ${loading ? '...' : 'Kirim'}
            </button>
          </form>
        </div>
      `}

      <div className="flex items-center gap-2.5">
        ${!open &&
        showTip &&
        html`
          <div className="hidden sm:flex items-center gap-2 bg-[#5B21B6] text-white text-xs px-3.5 py-2 rounded-xl shadow-lg max-w-[240px]">
            <span>Butuh bantuan memilih layanan? Tanya HILDA, yuk!</span>
            <button onClick=${() => setShowTip(false)} className="text-white/70 hover:text-white font-bold" aria-label="Tutup tip">✕</button>
          </div>
        `}

        <button
          onClick=${() => {
            setOpen((v) => !v);
            setShowTip(false);
          }}
          className="w-13 h-13 p-3 rounded-full bg-hilda-gradient text-white shadow-halo-elevated hover:scale-105 transition-transform flex items-center justify-center"
          aria-label="Buka asisten HILDA"
        >
          <svg viewBox="0 0 24 24" className="w-6 h-6" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M6 4v6a6 6 0 0 0 12 0V4" />
            <path d="M12 16v3a3 3 0 0 0 6 0v-2" />
            <path d="M19 3l.6 1.4L21 5l-1.4.6L19 7l-.6-1.4L17 5l1.4-.6z" fill="currentColor" stroke="none" />
          </svg>
        </button>
      </div>
    </div>
  `;
}
