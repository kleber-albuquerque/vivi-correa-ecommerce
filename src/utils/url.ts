// ============================================================
//  src/utils/url.ts — Helper central de URLs do projeto
// ============================================================
//
//  Problema que este arquivo resolve:
//    - O Astro gera `import.meta.env.BASE_URL` que em dev é '/' e em
//      produção (GitHub Pages) é '/vivi-correa-ecommerce/'.
//    - Se você concatenar na mão, é fácil errar a barra e gerar
//      '/vivi-correa-ecommercecolares' ou '//aneis'.
//
//  Solução: uma única função `path()` que sempre faz o join correto.
//
//  COMO USAR nos .astro:
//
//    import { path } from '../utils/url';
//
//    <a href={path('aneis')}>                  -> /vivi-correa-ecommerce/aneis
//    <img src={path('logo.png')} />            -> /vivi-correa-ecommerce/logo.png
//    <a href={path('colecoes', slug)}>         -> /vivi-correa-ecommerce/colecoes/meu-slug
//    <a href={path('produto', item.slug)}>     -> /vivi-correa-ecommerce/produto/anel-xxx
//
//  REGRAS:
//    - Nunca passe o primeiro segmento começando com '/'.
//    - A função já coloca a barra entre BASE_URL e o primeiro segmento.
//    - Em localhost tudo vira '/aneis', '/logo.png' etc.
// ============================================================

/**
 * Junta o BASE_URL do Astro com um ou mais segmentos de caminho,
 * garantindo exatamente uma barra entre eles.
 *
 * @example path('aneis')                        // dev: '/aneis'        | prod: '/vivi-correa-ecommerce/aneis'
 * @example path('produto', 'anel-de-prata')     // dev: '/produto/anel-de-prata'
 * @example path('logo.png')                     // dev: '/logo.png'
 */
export function path(...segments: string[]): string {
  const base = import.meta.env.BASE_URL as string;

  // Garante que o base termine com exatamente uma barra.
  const normalizedBase = base.endsWith('/') ? base : `${base}/`;

  // Remove barras iniciais/finais de cada segmento e descarta vazios.
  const cleanSegments = segments
    .map((s) => String(s).trim().replace(/^\/+|\/+$/g, ''))
    .filter((s) => s.length > 0);

  // Caso especial: chamada sem segmentos -> devolve o próprio base.
  if (cleanSegments.length === 0) {
    return normalizedBase;
  }

  return normalizedBase + cleanSegments.join('/');
}

/**
 * Variação que devolve caminho absoluto COM domínio (útil para
 * meta tags og:url, sitemap, links canônicos etc.).
 *
 * @example absoluteUrl('aneis')  // -> https://kleber-albuquerque.github.io/vivi-correa-ecommerce/aneis
 */
export function absoluteUrl(...segments: string[]): string {
  const site = import.meta.env.SITE ?? '';
  return site.replace(/\/+$/, '') + path(...segments);
}

/**
 * Constrói URL de busca mantendo o base. Útil para redirecionamentos
 * do formulário de busca.
 *
 * @example searchUrl('anel de prata')   // -> /vivi-correa-ecommerce/busca?q=anel%20de%20prata
 */
export function searchUrl(query: string): string {
  return path('busca') + `?q=${encodeURIComponent(query)}`;
}
