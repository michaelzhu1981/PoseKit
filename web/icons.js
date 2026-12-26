const lines = {
  grid: 'M4 3h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z M15 3h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1h-5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z M4 14h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-5a1 1 0 0 1 1-1Z M15 14h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1h-5a1 1 0 0 1-1-1v-5a1 1 0 0 1 1-1Z',
  list: 'M8 5h13M8 12h13M8 19h13M3 5h.5M3 12h.5M3 19h.5',
  stack: 'm12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
  cards: 'M8 6h12a1.5 1.5 0 0 1 1.5 1.5v12A1.5 1.5 0 0 1 20 21H8a1.5 1.5 0 0 1-1.5-1.5v-12A1.5 1.5 0 0 1 8 6ZM3 17V4.5A1.5 1.5 0 0 1 4.5 3H17M10 10.5h8M10 14h5',
  book: 'M12 6C9.5 4 6 3.4 2 4.5v14c4-1.1 7.5-.5 10 1.5 2.5-2 6-2.6 10-1.5v-14C18 3.4 14.5 4 12 6v14',
  help: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 4.7 2.5Q12 12.6 12 14M12 17h.01',
  plus: 'M12 5v14M5 12h14',
  addAll: 'M3 5h16M3 11h10M3 17h7M18 13v8M14 17h8',
  check: 'M5 12l4.5 4.5L19 7',
  close: 'M6 6l12 12M18 6 6 18',
  heart: 'M20.8 5.9a5.5 5.5 0 0 0-7.8 0l-1 1-1-1a5.5 5.5 0 1 0-7.8 7.8L12 22l8.8-8.3a5.5 5.5 0 0 0 0-7.8Z',
  search: 'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M16 16l5 5',
  sort: 'M3 6h11M3 12h8M3 18h5M18 4v16m-4-4 4 4 4-4',
  down: 'm6 9 6 6 6-6', up: 'm6 15 6-6 6 6',
  left: 'm15 6-6 6 6 6', right: 'm9 6 6 6-6 6',
  edit: 'm15 5 4 4M4 16 17 3a1.5 1.5 0 0 1 2 0l2 2a1.5 1.5 0 0 1 0 2L8 20l-5 1z',
  file: 'M6 2.5h8l5 5v13a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-17a1 1 0 0 1 1-1ZM13.5 3v5H19',
  new: 'M14 21H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h9l5 5v3M13 3v6h6M18 13v8M14 17h8',
  save: 'M4 3h12l5 5v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1ZM7 3v6h9V3M7 21v-8h10v8',
  eye: 'M2 12Q12-4 22 12 12 28 2 12ZM15.2 12a3.2 3.2 0 1 1-6.4 0 3.2 3.2 0 1 1 6.4 0',
  camera: 'M4 7h3l2-3h6l2 3h3a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2ZM16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
  download: 'M12 3v12M7 10l5 5 5-5M3 15v4q0 2 2 2h14q2 0 2-2v-4',
  upload: 'M12 16V3m-5 5 5-5 5 5M3 15v4q0 2 2 2h14q2 0 2-2v-4',
  trash: 'M3 6h18M9 6V3h6v3M5 6l1 14q0 1 1 1h10q1 0 1-1l1-14M10 10v7M14 10v7',
  grip: 'M9 5h.01M15 5h.01M9 12h.01M15 12h.01M9 19h.01M15 19h.01',
  menu: 'M3 5h18M3 12h18M3 19h18',
  zoom: 'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6M7 10h6M10 7v6',
  standing: 'M7 13V9q0-2 2-2h6q2 0 2 2v4M10 10v4l-1 7M14 10v4l1 7',
  sitting: 'M9 7v5q0 2 2 2h6l1 7M4 9v8h9M6 17v4M12 17v4M9 8l4 3h3',
  leaning: 'M4 3v18M9 7l-2 7 6 1 3 6M7 14l2 7M9 7l3 4 4-1',
  squatting: 'M10 7l-4 8 8-2 1 7H9M10 7l3 4 6 1M6 15l5 4',
  kneeling: 'M9 7v7l5 6H5M9 14l7-1 1 7h3M9 8l4 3h4',
  lying: 'M2 19h20M6 14l5 1 5-5 6 5M10 15h10M2 15h4',
  motion: 'M4 12l3-5 5 1 3 4h5M12 8l-3 6 5 2 1 5M9 14l-2 4-5 1',
  back: 'M8 7l-2 7M16 7l2 7M8 7q4 3 8 0M10 9v5l-1 7M14 9v5l1 7M17 3h4l-2-2M21 3l-2 2',
  table: 'M3 11h18M5 11v9M19 11v9M3 8l4-2 5 3h6M6 7l-2 4',
  stairs: 'M2 20h6v-5h5v-5h5V5h4',
  props: 'M4 10h16l1 10H3zM8 12V7a4 4 0 0 1 8 0v5',
  other: 'M5 12h.01M12 12h.01M19 12h.01'
};

const heads = {
  standing:[12,3.5], sitting:[9,3.5], leaning:[10,3.5], squatting:[12,4],
  kneeling:[9,3.5], lying:[4,11], motion:[14,4], back:[12,3.5], table:[15,5.5]
};

export function icon(name, size = 18) {
  const head = heads[name];
  const weight = ['grip', 'other'].includes(name) ? 3.4 : name === 'check' ? 2.5 : 1.8;
  return `<svg class="icon i-${name}" aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${weight}" stroke-linecap="round" stroke-linejoin="round">
    ${head ? `<circle cx="${head[0]}" cy="${head[1]}" r="1.85"/>` : ''}
    <path d="${lines[name]}"/></svg>`;
}
