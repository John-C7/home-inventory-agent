import { useColorScheme } from "react-native";
import { TOKENS } from "./tokens";

export type Colour = keyof typeof TOKENS;
export type Theme = Record<Colour, string> & { dark: boolean };

const side = (i: 0 | 1): Theme =>
  ({ ...Object.fromEntries(Object.entries(TOKENS).map(([k, v]) => [k, v[i]])), dark: i === 1 }) as Theme;
const LIGHT = side(0), DARK = side(1);

export const useTheme = () => (useColorScheme() === "dark" ? DARK : LIGHT);
