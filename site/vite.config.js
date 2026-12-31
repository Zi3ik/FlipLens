import {defineConfig} from 'vite'
import tailwind from '@tailwindcss/vite'
export default defineConfig({base:'./',plugins:[tailwind(),{name:'version',transformIndexHtml(html){return html.replace('./app.js','./app.js?v=18').replace('./index.css','./index.css?v=18')}}],build:{assetsInlineLimit:100000,rollupOptions:{output:{entryFileNames:'app.js',assetFileNames:'[name][extname]'}}}})
