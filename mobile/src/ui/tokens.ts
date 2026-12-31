/** The dashboard's colours (web/src/styles/tokens.css), light and dark. A test keeps the two the same. */
export const TOKENS = {
  paper: ["#f1f4f4", "#0e1315"], surface: ["#ffffff", "#161d20"], "surface-2": ["#e8edee", "#20292d"],
  ink: ["#10191c", "#e8eeef"], "ink-2": ["#4a575c", "#a7b4b8"], "ink-3": ["#58666b", "#8d9ba0"],
  line: ["#dbe2e4", "#283337"], control: ["#748287", "#6c7d84"],
  accent: ["#0a6b64", "#5ccabf"], "on-accent": ["#ffffff", "#04211e"], "accent-soft": ["#d5ecea", "#10322f"], "accent-ink": ["#07544f", "#84dbd1"],
  pin: ["#c47a12", "#efa443"], "pin-ink": ["#8a4b00", "#f3b867"], "pin-soft": ["#fbe9cb", "#33260f"],
  "warn-soft": ["#fbecd0", "#2e2410"], warn: ["#8a5600", "#e6b35b"], "crit-soft": ["#fae1da", "#3a1a12"], "crit-ink": ["#93300f", "#ffad95"],
  "toast-action": ["#7ed8cf", "#0a6b64"],
  plate: ["#e3e9ea", "#bfc9cc"], "plate-line": ["#7c898d", "#525d61"], "line-strong": ["#c0cbce", "#3a494f"], ok: ["#3f7a2a", "#9bd36f"], "ok-soft": ["#e0f0da", "#182a16"], "ok-ink": ["#2f5e1e", "#b4e08f"],
} as const;
