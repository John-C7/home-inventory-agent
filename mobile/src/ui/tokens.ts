/** The dashboard's colours (web/src/styles/tokens.css), light and dark. A test keeps the two the same. */
export const TOKENS = {
  paper: ["#f6f4ef", "#121513"], surface: ["#fffdf9", "#191d1b"], "surface-2": ["#efebe3", "#202522"],
  ink: ["#1e2320", "#e9e7e1"], "ink-2": ["#565d58", "#a8ada6"], "ink-3": ["#606762", "#8e948d"],
  line: ["#e3ded4", "#2b312d"], control: ["#8d8578", "#6f7871"],
  accent: ["#0d6661", "#5fc4ba"], "on-accent": ["#ffffff", "#062320"], "accent-soft": ["#dcede9", "#143230"], "accent-ink": ["#0a524e", "#86d8cf"],
  pin: ["#c47a12", "#efa443"], "pin-ink": ["#8a4b00", "#f3b867"], "pin-soft": ["#f8e9d0", "#33260f"],
  "warn-soft": ["#f7ead2", "#2e2410"], warn: ["#8a5600", "#e6b35b"], "crit-soft": ["#f8e2da", "#3a1a12"], "crit-ink": ["#93300f", "#ffad95"],
  "toast-action": ["#7fd3ca", "#0d6661"],
} as const;
