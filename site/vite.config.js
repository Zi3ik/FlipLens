import {defineConfig} from 'vite'
import tailwind from '@tailwindcss/vite'
export default defineConfig({base:'./',plugins:[tailwind()],build:{assetsInlineLimit:100000,rollupOptions:{output:{entryFileNames:'app.js',assetFileNames:'[name][extname]'}}}})
