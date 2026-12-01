#!/usr/bin/env python3
# ============================================================
#  migrate.py — Aplica correções automáticas de BASE_URL no projeto Astro
# ============================================================
#
#  USO (sempre RODE o diagnose.py ANTES):
#     python3 migrate.py /caminho/do/projeto            # apenas mostra o que mudaria (--dry-run)
#     python3 migrate.py /caminho/do/projeto --apply     # reescreve os arquivos
#
#  O QUE ELE FAZ:
#    1. Garante que `src/utils/url.ts` existe (copia o helper se faltar).
#    2. Em cada arquivo .astro / .tsx:
#       - Adiciona o import { path } from '../utils/url' (caminho relativo
#         calculado automaticamente) se ainda não existir.
#       - Substitui:
#           href="/aneis"               -> href={path('aneis')}
#           href="/produto/anel-x"      -> href={path('produto', 'anel-x')}
#           src="/logo.png"             -> src={path('logo.png')}
#           href={`/${slug}`}           -> href={path(String(slug))}
#         ...e variações similares.
#    3. NÃO mexe em:
#       - Links externos (http://, https://, //)
#       - Âncoras (#...)
#       - mailto:, tel:
#       - Caminhos dentro de <a href="/">{...}</a> raiz
#
#  AVISO: faça commit antes de rodar --apply. O script tenta ser
#  conservador mas pode cometer erros em casos incomuns. Rode
#  o diagnose.py depois para conferir o que sobrou.
# ============================================================

import os
import re
import shutil
import sys
from pathlib import Path

EXTS = {'.astro', '.tsx', '.ts', '.js', '.jsx'}
IGNORE_DIRS = {
    'node_modules', '.git', 'dist', '.astro', '.output',
    '.vscode', '.idea', 'public', '.cache', '.pagefind'
}

# Caminho do helper dentro do projeto alvo
HELPER_REL = 'src/utils/url.ts'

# Conteúdo do helper (espelha o que está em kit-base-astro/src/utils/url.ts)
HELPER_CONTENT = '''// ============================================================
//  src/utils/url.ts — Helper central de URLs do projeto
//  (gerado automaticamente pelo migrate.py do kit-base-astro)
// ============================================================

export function path(...segments: string[]): string {
  const base = import.meta.env.BASE_URL as string;
  const normalizedBase = base.endsWith('/') ? base : `${base}/`;
  const cleanSegments = segments
    .map((s) => String(s).trim().replace(/^\\/+|\\/+$/g, ''))
    .filter((s) => s.length > 0);
  if (cleanSegments.length === 0) {
    return normalizedBase;
  }
  return normalizedBase + cleanSegments.join('/');
}

export function absoluteUrl(...segments: string[]): string {
  const site = import.meta.env.SITE ?? '';
  return site.replace(/\\/+$/, '') + path(...segments);
}

export function searchUrl(query: string): string {
  return path('busca') + `?q=${encodeURIComponent(query)}`;
}
'''

# -------------------- reescrita por arquivo --------------------

def ensure_helper(project_root: Path, apply: bool) -> None:
    helper_path = project_root / HELPER_REL
    if helper_path.exists():
        print(f'  [OK] helper já existe: {HELPER_REL}')
        return
    if not apply:
        print(f'  [DRY] criaria {HELPER_REL}')
        return
    helper_path.parent.mkdir(parents=True, exist_ok=True)
    helper_path.write_text(HELPER_CONTENT, encoding='utf-8')
    print(f'  [CRIADO] {HELPER_REL}')


def relative_import_path(file_path: Path, project_root: Path) -> str:
    """Devolve string de import relativa para src/utils/url.ts a partir de file_path."""
    helper_abs = (project_root / HELPER_REL).resolve()
    file_abs = file_path.resolve()
    # caminho relativo do arquivo para o helper
    rel = os.path.relpath(helper_abs, start=file_abs.parent)
    # normaliza barras
    rel = rel.replace(os.sep, '/')
    # garante prefixo './' ou '../'
    if not rel.startswith('.'):
        rel = './' + rel
    # remove a extensão .ts (importações TS não a usam)
    if rel.endswith('.ts'):
        rel = rel[:-3]
    return rel


# Regex de captura para substituições
RE_HREF_STATIC = re.compile(
    r'href\s*=\s*"(/(?!/)[^"]*)"'
)
RE_SRC_STATIC = re.compile(
    r'(<(?:img|script|link|source|video|audio)\b[^>]*?\bsrc\s*=\s*)"(/(?!/)[^"]*)"',
    re.IGNORECASE
)
# Template literal geral: href={`<conteudo>`} — captura tudo entre backticks
RE_HREF_TPL_GENERAL = re.compile(
    r'href\s*=\s*\{\s*`([^`]*)`\s*\}'
)
# Igual mas para src dentro de img/script/link/source/video/audio
RE_SRC_TPL_GENERAL = re.compile(
    r'(<(?:img|script|link|source|video|audio)\b[^>]*?\bsrc\s*=\s*)\{\s*`([^`]*)`\s*\}',
    re.IGNORECASE
)
RE_HREF_BRACE_SLASH = re.compile(
    r'href\s*=\s*\{\s*"/(?!/)([^"]*)"\s*\}'
)
RE_LOCATION_HREF = re.compile(
    r'((?:window\.)?location(?:\.href)?)\s*=\s*["\']/(?!/)([^"\']+)["\']'
)
RE_FETCH = re.compile(
    r'fetch\s*\(\s*["\']/(?!/)([^"\']+)["\']\s*\)'
)
# NOVO: Concatenacao manual import.meta.env.BASE_URL + 'xxx' ou + `xxx`
# Captura o separador (aspas/crase) e o conteudo
RE_BASE_CONCAT = re.compile(
    r'import\.meta\.env\.BASE_URL\s*\+\s*'
    r'(?:"([^"]*)"|\'([^\']*)\'|`([^`]*)`)'
)
# NOVO: href="word" (relativo sem barra) — apenas segmento unico simples
# Exclui: http(s)://, //, mailto:, tel:, #, /, ${ (expressoes), path( (helper ja aplicado)
RE_HREF_BARE_RELATIVE = re.compile(
    r'href\s*=\s*"((?!https?://|//|mailto:|tel:|#|/|\$\{|path\()[a-zA-Z][a-zA-Z0-9_-]*)"'
)

# NOVO: imports órfãos depois de frontmatter já fechado
# Padrão: ---\n<conteúdo>\n---\n<imports órfãos>\n---\n<resto>
RE_ORPHAN_IMPORTS = re.compile(
    r'^---\s*\n'
    r'((?:[^\n]*\n)*?)'
    r'---\s*\n'
    r'((?:[ \t]*import\s+[^\n]*;\n)+)'
    r'---\s*\n'
)

# CASO 4: imports órfãos + --- soltos no MEIO do corpo HTML (longe do
# frontmatter real). Ex.: dentro de <body>, aparece "import X ...; ---"
# como texto visível. Regex captura 1+ imports seguidos de ---.
RE_ORPHAN_IN_BODY = re.compile(
    r'((?:[ \t]*import\s+[^\n]*;\n)+)'
    r'---[ \t]*(?:\n|$)'
)


def repair_astro_frontmatter(text: str) -> tuple:
    """
    Repara frontmatter quebrado em arquivo .astro.
    Devolve (texto_corrigido, descricao) ou (text, '') se não precisar.

    CASO 1 — falta o --- de abertura na linha 1:
        import Header from ...;          ->    ---
        ---                                     import Header from ...;
        <Header />                               ---
                                                <Header />

    CASO 2 — imports órfãos depois de frontmatter fechado (com segundo ---):
        ---                                ->    ---
        import { path } from ...;                import { path } from ...;
        ---                                      import Header from ...;
        import Header from ...;                  ---
        ---                                      <Header />
        <Header />

    CASO 3 — imports órfãos depois de frontmatter fechado (sem segundo ---):
        ---                                ->    ---
        const produtos = ...;                    const produtos = ...;
        ---                                      import Header from ...;
        import Header from ...;                  ---
        <Header />                               <Header />

    CASO 4 — imports órfãos + --- soltos no MEIO do corpo HTML:
        ---                                ->    ---
        <frontmatter íntegro>                    <frontmatter íntegro>
        ---                                      ---
        <body>...                                <body>...
          import Header ...;   <- órfão          <Header />   (import real já está no topo)
          ---                  <- órfão
          <Header />
    """
    # CASO 1: não começa com ---
    if not text.startswith('---'):
        lines = text.split('\n')
        for i, line in enumerate(lines[:50]):
            if line.strip() == '---':
                return '---\n' + text, 'adicionado "---" na linha 1 (abertura de frontmatter)'
        # Sem --- nas primeiras 50 linhas — provavelmente HTML puro, não mexe
        return text, ''

    # CASO 2: imports órfãos após frontmatter fechado (com segundo ---)
    m = RE_ORPHAN_IMPORTS.match(text)
    if m:
        frontmatter_content = m.group(1)
        orphan_imports = m.group(2)
        rest = text[m.end():]
        new_text = f'---\n{frontmatter_content}{orphan_imports}---\n{rest}'
        return new_text, 'imports órfãos mesclados de volta no frontmatter (com 2º ---)'

    # CASO 3: imports órfãos após frontmatter fechado (sem segundo ---)
    m = re.match(r'^(---\s*\n)((?:[^\n]*\n)*?)(---\s*\n)', text)
    if m:
        opening = m.group(1)
        frontmatter_content = m.group(2)
        closing = m.group(3)
        rest = text[m.end():]
        lines = rest.split('\n')

        orphan_imports = []
        consumed = 0
        seen_import = False
        for i, line in enumerate(lines):
            s = line.strip()
            if s == '':
                if seen_import:
                    break
                consumed = i + 1
                continue
            if s.startswith('import ') or s.startswith('import\t'):
                orphan_imports.append(line)
                seen_import = True
                consumed = i + 1
                continue
            break

        if orphan_imports:
            orphan_block = '\n'.join(orphan_imports) + '\n'
            new_frontmatter = opening + frontmatter_content + orphan_block + closing
            new_rest = '\n'.join(lines[consumed:])
            new_text = new_frontmatter + new_rest
            n = len(orphan_imports)
            return new_text, f'{n} import(s) órfão(s) movido(s) para dentro do frontmatter'

    # CASO 4: imports órfãos + --- soltos no MEIO do corpo HTML
    # O frontmatter real já fechou, mas tem um "falso frontmatter" embutido
    # no body. Remove o import órfão e o --- que o acompanha.
    lines = text.split('\n')
    closing_line = None
    for i in range(1, len(lines)):
        if lines[i].strip() == '---':
            closing_line = i
            break
    if closing_line is not None:
        frontmatter_part = '\n'.join(lines[:closing_line + 1]) + '\n'
        body_part = '\n'.join(lines[closing_line + 1:])
        matches = RE_ORPHAN_IN_BODY.findall(body_part)
        if matches:
            new_body = RE_ORPHAN_IN_BODY.sub('', body_part)
            new_text = frontmatter_part + new_body
            n = len(matches)
            return new_text, f'{n} bloco(s) de imports órfãos + --- removidos do corpo HTML'

    return text, ''


def build_path_call(content: str):
    """
    Converte um caminho interno (estático OU template) em uma expressão TS
    que monta a URL completa usando path().

    Aceita conteúdo nos formatos:
      - '/path'                          (caminho absoluto interno)
      - 'path'                           (relativo — só se vier via base_concat)
      - '${import.meta.env.BASE_URL}xxx' (template já com BASE_URL inline)
      - 'import.meta.env.BASE_URLxxx'    (raro, sem ${})

    Devolve uma string TS como:
      - path('editar')                                   (caso simples)
      - path('editar') + '?id=5'                         (com query estática)
      - path('editar') + `?id=${produto.id}`             (com query dinâmica)
      - path('produto', String(slug)) + '#avaliacoes'    (com hash)

    Devolve None se o conteúdo não for um caminho interno
    (URL externa, mailto:, ancoras soltas, etc.).
    """
    # Rejeita URLs externas / protocolos / ancoras soltas
    stripped = content.lstrip()
    if stripped.startswith(('http://', 'https://', '//', 'mailto:', 'tel:', '#')):
        return None

    # NOVO: detecta e remove prefixo ${import.meta.env.BASE_URL}
    base_marker = '${import.meta.env.BASE_URL}'
    base_marker_raw = 'import.meta.env.BASE_URL'
    has_base_prefix = False

    if content.startswith(base_marker):
        content = content[len(base_marker):]
        has_base_prefix = True
    elif content.startswith(base_marker_raw):
        content = content[len(base_marker_raw):]
        has_base_prefix = True

    # Se NÃO tem prefixo BASE_URL, exige que comece com '/'
    # (evita converter strings relativas ambiguas como './checkout' ou 'mailto:')
    if not has_base_prefix:
        if not content.startswith('/'):
            return None
        content = content[1:]  # remove a barra inicial
    else:
        # Tem prefixo BASE_URL: remove '/' opcional logo após
        if content.startswith('/'):
            content = content[1:]

    body = content

    # Caso especial: vazio -> path() puro (só o BASE_URL)
    if not body:
        return 'path()'

    # Separa path de query (?...) e hash (#...)
    cut_idx = -1
    for ch in ('?', '#'):
        idx = body.find(ch)
        if idx >= 0 and (cut_idx < 0 or idx < cut_idx):
            cut_idx = idx

    if cut_idx >= 0:
        path_part = body[:cut_idx]
        suffix = body[cut_idx:]
    else:
        path_part = body
        suffix = ''

    # Tokeniza path_part em partes estáticas e expressões ${...}
    tokens = []
    i = 0
    while i < len(path_part):
        if path_part[i:i+2] == '${':
            depth = 1
            j = i + 2
            while j < len(path_part) and depth > 0:
                if path_part[j] == '{':
                    depth += 1
                elif path_part[j] == '}':
                    depth -= 1
                if depth > 0:
                    j += 1
            if depth != 0:
                return None
            expr = path_part[i+2:j]
            tokens.append(('expr', expr))
            i = j + 1
        else:
            nxt = path_part.find('${', i)
            if nxt == -1:
                nxt = len(path_part)
            tokens.append(('static', path_part[i:nxt]))
            i = nxt

    args = []
    for kind, value in tokens:
        if kind == 'static':
            for seg in value.split('/'):
                if seg:
                    args.append(f"'{seg}'")
        else:
            args.append(f'String({value})')

    if args:
        path_call = 'path(' + ', '.join(args) + ')'
    else:
        path_call = 'path()'

    if not suffix:
        return path_call

    if '${' in suffix:
        suffix_ts = f'`{suffix}`'
    else:
        escaped = suffix.replace("'", "\\'")
        suffix_ts = f"'{escaped}'"

    return f'{path_call} + {suffix_ts}'


# Mantida por compatibilidade — agora delega para build_path_call
def segments_from_path(p: str):
    """Converte 'produto/anel-x' (sem barra inicial) em path(...)."""
    # Se não começa com '/', adiciona para reuse do build_path_call
    if not p.startswith('/'):
        p = '/' + p
    return build_path_call(p)


def parse_template_to_path(content: str):
    """Converte conteúdo de template literal em path(...) + sufixo.
    Mantida por compatibilidade — delega para build_path_call."""
    return build_path_call(content)


def rewrite_file(file_path: Path, project_root: Path, apply: bool):
    text = file_path.read_text(encoding='utf-8', errors='replace')
    original = text
    changes = []

    # 0) PRÉ-CONFERÊNCIA: se for .astro, garantir que o frontmatter está íntegro.
    #    Caso contrário, as substituições abaixo podem piorar o arquivo.
    if file_path.suffix.lower() == '.astro':
        repaired, repair_desc = repair_astro_frontmatter(text)
        if repair_desc:
            text = repaired
            changes.append(f'[frontmatter reparado] {repair_desc}')

    # 1) href="/produto/anel"  ->  href={path('produto', 'anel')}
    def sub_href_static(m):
        p = m.group(1).lstrip('/')
        expr = segments_from_path(p)
        if not expr:
            return m.group(0)
        changes.append(f'href="/{p}" -> href={{{expr}}}')
        return f'href={{{expr}}}'

    text = RE_HREF_STATIC.sub(sub_href_static, text)

    # 2) src="/logo.png" dentro de img/script/link/source
    def sub_src_static(m):
        prefix, p = m.group(1), m.group(2).lstrip('/')
        expr = segments_from_path(p)
        if not expr:
            return m.group(0)
        changes.append(f'src="/{p}" -> src={{{expr}}}')
        return f'{prefix}{{{expr}}}'

    text = RE_SRC_STATIC.sub(sub_src_static, text)

    # 3) Template literals gerais: href={`...`} -> path(...)
    #    Cobre: href={`/aneis`}, href={`/produto/${slug}`}, href={`/${cat}`},
    #           href={`/a/${x}/b`}, etc.
    def sub_href_tpl_general(m):
        content = m.group(1)
        expr = parse_template_to_path(content)
        if not expr:
            return m.group(0)  # URL externa/âncora/etc — não mexe
        changes.append(f'href={{`{content}`}} -> href={{{expr}}}')
        return f'href={{{expr}}}'

    text = RE_HREF_TPL_GENERAL.sub(sub_href_tpl_general, text)

    # 4) Template literals em src: <img src={`/...`} /> -> src={path(...)}
    def sub_src_tpl_general(m):
        prefix, content = m.group(1), m.group(2)
        expr = parse_template_to_path(content)
        if not expr:
            return m.group(0)
        changes.append(f'src={{`{content}`}} -> src={{{expr}}}')
        return f'{prefix}{{{expr}}}'

    text = RE_SRC_TPL_GENERAL.sub(sub_src_tpl_general, text)

    # 5) href={"/produto/xxx"} (entre chaves mas string literal)
    def sub_href_brace_slash(m):
        p = m.group(1).lstrip('/')
        expr = segments_from_path(p)
        if not expr:
            return m.group(0)
        changes.append(f'href={{"/{p}"}} -> href={{{expr}}}')
        return f'href={{{expr}}}'

    text = RE_HREF_BRACE_SLASH.sub(sub_href_brace_slash, text)

    # 6) location = '/carrinho' -> location = path('carrinho')
    def sub_location(m):
        p = m.group(2).lstrip('/')
        expr = segments_from_path(p)
        if not expr:
            return m.group(0)
        changes.append(f'location="/{p}" -> location={expr}')
        return f'{m.group(1)} = {expr}'

    text = RE_LOCATION_HREF.sub(sub_location, text)

    # 7) fetch('/api/x') -> fetch(path('api', 'x'))
    def sub_fetch(m):
        p = m.group(1).lstrip('/')
        expr = segments_from_path(p)
        if not expr:
            return m.group(0)
        changes.append(f'fetch("/{p}") -> fetch({expr})')
        return f'fetch({expr})'

    text = RE_FETCH.sub(sub_fetch, text)

    # 8) NOVO: import.meta.env.BASE_URL + 'xxx' (ou + `xxx`) -> path(...)
    #    Cobre casos em JS como: window.location.href = BASE_URL + 'admin';
    def sub_base_concat(m):
        # group(1) = conteudo duplo-quoted, group(2) = single-quoted, group(3) = template literal
        content = m.group(1) if m.group(1) is not None else (
                  m.group(2) if m.group(2) is not None else m.group(3))
        if content is None:
            return m.group(0)
        # Prepend '/' para reuse do build_path_call (que exige '/' sem prefixo BASE_URL)
        if not content.startswith('/'):
            content_for_path = '/' + content
        else:
            content_for_path = content
        expr = build_path_call(content_for_path)
        if not expr:
            return m.group(0)
        changes.append(f'BASE_URL + "{content}" -> {expr}')
        return expr

    text = RE_BASE_CONCAT.sub(sub_base_concat, text)

    # 9) NOVO: href="aneis" (relativo sem barra, segmento unico)
    #    Cobre <a href="colecoes">, <a href="quem-somos">, etc.
    def sub_href_bare_relative(m):
        word = m.group(1)
        expr = f"path('{word}')"
        changes.append(f'href="{word}" -> href={{{expr}}}')
        return f'href={{{expr}}}'

    text = RE_HREF_BARE_RELATIVE.sub(sub_href_bare_relative, text)

    if text == original:
        return 0

    # Se houve mudanças, garantir import do helper
    if 'from ' in text and 'utils/url' in text:
        # já tem import parecido
        pass
    else:
        import_path = relative_import_path(file_path, project_root)
        import_line = f"import {{ path }} from '{import_path}';\n"

        # Em .astro: import DEVE ficar dentro do frontmatter --- ... ---
        # Em .ts/.tsx/.js/.jsx: import vai no topo do arquivo
        is_astro = file_path.suffix.lower() == '.astro'

        if is_astro:
            # Procura frontmatter de abertura: ^--- na primeira linha
            opening = re.match(r'^---\s*\n', text)
            if opening:
                # Procura o fechamento: \n--- em uma linha sozinha
                closing = re.search(r'\n---\s*(?:\n|$)', text)
                if closing:
                    # Inserir ANTES do --- de fechamento (ou seja, na posição
                    # do \n que precede o ---)
                    insert_pos = closing.start() + 1  # logo apos o \n
                    text = text[:insert_pos] + import_line + text[insert_pos:]
                    changes.append('adicionado import { path } dentro do frontmatter')
                else:
                    # Frontmatter aberto mas não fechado — improvável, mas safe fallback
                    text = import_line + text
                    changes.append('import adicionado no topo (frontmatter nao fechado)')
            else:
                # Arquivo .astro sem frontmatter — adiciona um frontmatter mínimo
                # no topo contendo só o import
                text = f'---\n{import_line}---\n{text}'
                changes.append('criado frontmatter mínimo com import { path }')
        else:
            # .ts/.tsx/.js/.jsx — import no topo
            text = import_line + text
            changes.append('import adicionado no topo do arquivo')

    if not apply:
        print(f'\n  [DRY] {file_path.relative_to(project_root)}')
        for c in changes:
            print(f'       - {c}')
        return len(changes)

    file_path.write_text(text, encoding='utf-8')
    print(f'\n  [APLICADO] {file_path.relative_to(project_root)}  ({len(changes)} mudanças)')
    for c in changes:
        print(f'       - {c}')
    return len(changes)


def main():
    if len(sys.argv) < 2:
        print('USO: python3 migrate.py /caminho/do/projeto [--apply]')
        sys.exit(1)

    root = Path(sys.argv[1]).resolve()
    apply = '--apply' in sys.argv

    if not root.exists():
        print(f'ERRO: pasta não encontrada: {root}')
        sys.exit(1)

    print('=' * 70)
    print(f'  MIGRAÇÃO BASE_URL  —  projeto: {root}')
    print(f'  modo: {"APLICAR" if apply else "DRY-RUN (use --apply para gravar)"}')
    print('=' * 70)

    # 0. helper
    print('\n[1/2] Helper src/utils/url.ts')
    ensure_helper(root, apply)

    # 1. reescrita dos arquivos
    print('\n[2/2] Reescrita de links em arquivos .astro/.tsx/.ts/.js/.jsx')
    total = 0
    files_changed = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        for fname in filenames:
            ext = os.path.splitext(fname)[1].lower()
            if ext not in EXTS:
                continue
            fpath = Path(dirpath) / fname
            n = rewrite_file(fpath, root, apply)
            if n > 0:
                total += n
                files_changed += 1

    print('\n' + '=' * 70)
    print(f'  RESUMO: {total} substituição(ões) em {files_changed} arquivo(s)')
    if not apply and total > 0:
        print('  Rode novamente com --apply para reescrever os arquivos.')
    if apply:
        print('  Agora rode: python3 diagnose.py para conferir o que sobrou.')
    print('=' * 70)


if __name__ == '__main__':
    main()
