import { html } from '../utils/html.js';

export function HalodocLogo({ className = 'h-7' }) {
  return html`
    <div className=${`inline-flex items-center gap-2 ${className}`}>
      <div className="w-8 h-8 rounded-full bg-halo-primary flex items-center justify-center text-white shadow-sm">
        <svg viewBox="0 0 24 24" className="w-5 h-5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M6 4v6a6 6 0 0 0 12 0V4" />
          <circle cx="18" cy="4" r="1.5" fill="currentColor" stroke="none" />
          <circle cx="6" cy="4" r="1.5" fill="currentColor" stroke="none" />
          <path d="M12 16v3a3 3 0 0 0 6 0v-2" />
        </svg>
      </div>
      <span className="text-xl font-extrabold tracking-tight text-halo-primary">halodoc</span>
    </div>
  `;
}

export function ServiceIcon({ type, size = 'md' }) {
  const dim = size === 'lg' ? 'w-14 h-14' : 'w-12 h-12';
  const iconDim = size === 'lg' ? 'w-7 h-7' : 'w-6 h-6';

  const map = {
    chat: {
      bg: 'bg-[#E8EEF9]',
      fg: 'text-[#1E3A8A]',
      svg: html`<svg className=${iconDim} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" /><path d="M12 7v4m-2-2h4" stroke="#E0004D" strokeWidth="2.2" /></svg>`,
    },
    pharmacy: {
      bg: 'bg-[#E8EEF9]',
      fg: 'text-halo-primary',
      svg: html`<svg className=${iconDim} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"><rect x="3" y="7" width="18" height="13" rx="2" /><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" /><path d="M12 11v5m-2.5-2.5h5" strokeWidth="2.2" /></svg>`,
    },
    homecare: {
      bg: 'bg-[#E8EEF9]',
      fg: 'text-[#1E40AF]',
      svg: html`<svg className=${iconDim} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"><path d="M3 10l9-7 9 7v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /><path d="M12 10v6m-3-3h6" stroke="#E0004D" strokeWidth="2.2" /></svg>`,
    },
    appointment: {
      bg: 'bg-[#E8EEF9]',
      fg: 'text-[#1E3A8A]',
      svg: html`<svg className=${iconDim} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"><rect x="3" y="4" width="18" height="18" rx="2" /><path d="M16 2v4M8 2v4M3 10h18" /><path d="M12 13v4m-2-2h4" stroke="#E0004D" strokeWidth="2.2" /></svg>`,
    },
    halofit: {
      bg: 'bg-[#E6F4EE]',
      fg: 'text-halo-emeraldDark',
      svg: html`<span className="text-[11px] font-extrabold italic tracking-tight text-halo-emeraldDark">halofit</span>`,
    },
    insurance: {
      bg: 'bg-[#E8EEF9]',
      fg: 'text-[#0284C7]',
      svg: html`<svg className=${iconDim} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" /><path d="M12 8v6m-3-3h6" stroke="#E0004D" strokeWidth="2.2" /></svg>`,
    },
    articles: {
      bg: 'bg-[#FDF0F3]',
      fg: 'text-halo-primary',
      svg: html`<svg className=${iconDim} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" /><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" /><path d="M8 7h8M8 11h6" /></svg>`,
    },
    portal: {
      bg: 'bg-[#F3E8FF]',
      fg: 'text-halo-plum',
      svg: html`<svg className=${iconDim} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"><rect x="2" y="3" width="20" height="14" rx="2" /><path d="M8 21h8M12 17v4" /></svg>`,
    },
    predict: {
      bg: 'bg-[#FDF0F3]',
      fg: 'text-halo-primary',
      svg: html`<svg className=${iconDim} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"><path d="M3 12h4l3-8 4 16 3-8h4" /><circle cx="19" cy="5" r="2" fill="#6B2172" stroke="none" /></svg>`,
    },
  };

  const item = map[type] || map.chat;
  return html`
    <div className=${`${dim} rounded-full ${item.bg} ${item.fg} flex items-center justify-center mx-auto transition-transform duration-200 group-hover:scale-105`}>
      ${item.svg}
    </div>
  `;
}

export function SearchIcon({ className = 'w-5 h-5' }) {
  return html`
    <svg className=${className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="11" cy="11" r="8" />
      <path d="m21 21-4.3-4.3" />
    </svg>
  `;
}

export function PinIcon({ className = 'w-4 h-4' }) {
  return html`
    <svg className=${className} viewBox="0 0 24 24" fill="currentColor">
      <path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5c-1.38 0-2.5-1.12-2.5-2.5s1.12-2.5 2.5-2.5 2.5 1.12 2.5 2.5-1.12 2.5-2.5 2.5z" />
    </svg>
  `;
}

export function CartIcon({ className = 'w-5 h-5' }) {
  return html`
    <svg className=${className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="9" cy="21" r="1" />
      <circle cx="20" cy="21" r="1" />
      <path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6" />
    </svg>
  `;
}

export function BellIcon({ className = 'w-5 h-5' }) {
  return html`
    <svg className=${className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
      <path d="M13.73 21a2 2 0 0 1-3.46 0" />
    </svg>
  `;
}
