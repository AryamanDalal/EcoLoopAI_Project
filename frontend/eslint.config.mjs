// ESLint flat config: Next's core-web-vitals + TypeScript presets (loaded through
// FlatCompat because eslint-config-next still ships eslintrc-style configs), plus the
// house formatting rules (4-space indent, double quotes, semicolons) that mirror
// .prettierrc so lint and format agree.
import { dirname } from "path";
import { fileURLToPath } from "url";
import { FlatCompat } from "@eslint/eslintrc";

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

const compat = new FlatCompat({
    baseDirectory: __dirname,
});

const eslintConfig = [
    ...compat.extends("next/core-web-vitals", "next/typescript"),
    {
        files: ["./**/*.{js,jsx,ts,tsx}"],
        rules: {
            indent: ["error", 4, { SwitchCase: 1 }],
            quotes: ["error", "double"],
            semi: ["error", "always"],
        },
    },
    {
        ignores: ["node_modules/**", ".next/**", "out/**", "build/**", "next-env.d.ts"],
    },
];

export default eslintConfig;
