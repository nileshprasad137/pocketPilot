// Finch design palette
export const colors = {
  // Paper tones
  paper:  '#f5f2ec',
  paper2: '#ede9e0',
  paper3: '#ddd8cc',

  // Ink
  ink:  '#0e0e0e',
  ink2: '#3a3a3a',
  ink3: '#7a7a7a',

  // Accent (orange-red)
  accent:  '#c8502a',
  accent2: '#e8845a',

  // Teal
  teal:  '#2a7c6f',
  teal2: '#e1f0ed',

  // Gold
  gold:  '#b89a4a',
  gold2: '#f5edda',

  // Sidebar (dark)
  ink_bg: '#0e0e0e',
};

export const radius = { sm: 8, md: 12, lg: 14 };
export const spacing = { xs: 4, sm: 8, md: 16, lg: 24, xl: 32 };

// Category → emoji + bg color
export const CATEGORY_STYLE: Record<string, { emoji: string; bg: string; color: string }> = {
  food:          { emoji: '🛵', bg: '#fef0eb', color: '#c8502a' },
  transport:     { emoji: '🚕', bg: '#e1f0ed', color: '#2a7c6f' },
  shopping:      { emoji: '🛍',  bg: '#f5edda', color: '#b89a4a' },
  utilities:     { emoji: '⚡',  bg: '#eef0fb', color: '#4a5ab5' },
  entertainment: { emoji: '🎬', bg: '#f0eaf8', color: '#7c4ab5' },
  health:        { emoji: '💊', bg: '#eaf3de', color: '#3B6D11' },
  income:        { emoji: '💼', bg: '#eaf3de', color: '#3B6D11' },
  transfer:      { emoji: '↔',  bg: '#eef0fb', color: '#4a5ab5' },
  salary:        { emoji: '💼', bg: '#eaf3de', color: '#3B6D11' },
  other:         { emoji: '💳', bg: '#f0f0f0', color: '#7a7a7a' },
};

export function categoryStyle(cat: string) {
  return CATEGORY_STYLE[cat?.toLowerCase()] ?? CATEGORY_STYLE.other;
}
