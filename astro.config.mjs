// ============================================================
//  astro.config.mjs — Vivi Corrêa (GitHub Pages + localhost)
// ============================================================
//
//  Estratégia: usar `base` DINÂMICO.
//    - Em desenvolvimento (npm run dev)      -> base = '/'           (localhost não quebra)
//    - Em produção  (npm run build / GitHub) -> base = '/vivi-correa-ecommerce/'
//
//  Assim o `import.meta.env.BASE_URL` sempre devolve o caminho correto
//  nos dois ambientes, sem precisar mexer em mais nada.
//
//  IMPORTANTE: o `base` em produção DEVE terminar com barra '/'.
//  O Astro então garante que BASE_URL = '/vivi-correa-ecommerce/'.
// ============================================================

import { defineConfig } from 'astro/config';
import tailwindcss from '@tailwindcss/vite';
import pagefind from 'astro-pagefind';

// Detecta se estamos em build de produção.
// Em `astro dev` essa variável é 'development'; em `astro build` é 'production'.
const isProduction = process.env.NODE_ENV === 'production';

// Nome do repositório no GitHub. Troque aqui se o repo mudar de nome.
const REPO_NAME = 'vivi-correa-ecommerce';

export default defineConfig({
  // Domínio completo do GitHub Pages (sem o subdiretório do repo).
  site: 'https://kleber-albuquerque.github.io',

  // Em produção: '/vivi-correa-ecommerce/'  (com barra no final!)
  // Em dev:      '/'                         (raiz do localhost)
  base: isProduction ? `/${REPO_NAME}/` : '/',

  integrations: [pagefind()],

  vite: {
    plugins: [tailwindcss()],
  },
});
