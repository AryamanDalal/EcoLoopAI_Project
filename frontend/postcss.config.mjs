// PostCSS pipeline: Tailwind v4 only. There is no tailwind.config.* file; the theme
// (palette, keyframes) lives in the @theme block of src/app/globals.css.
const postcssConfig = {
    plugins: {
        "@tailwindcss/postcss": {},
    },
};

export default postcssConfig;
