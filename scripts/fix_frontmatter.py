#!/usr/bin/env python3
# ============================================================
#  fix_frontmatter.py — Repara frontmatter quebrado em .astro
# ============================================================
#
#  USO:
#     python3 fix_frontmatter.py /caminho/do/projeto        # dry-run
#     python3 fix_frontmatter.py /caminho/do/projeto --apply # reescreve
#
#  O que ele conserta:
#
#  CASO 1 — Falta o --- de abertura na linha 1
#  ---------------------------------------------
#  Antes (quebrado):           Depois (correto):
#  import Header from ...;     ---
#  ---                         import Header from ...;
#  <Header />                  ---
#                              <Header />
#
#  CASO 2 — Imports órfãos depois de um frontmatter já fechado
#  ---------------------------------------------
#  Antes (quebrado, possivelmente causado por migrate.py antigo):
#  ---
#  import { path } from ...;
#  ---
#  import Header from ...;       <- órfão (vira texto na página)
#  ---                            <- órfão
#  <Header />
#
#  Depois (correto):
#  ---
#  import { path } from ...;
#  import Header from ...;
#  ---
#  <Header />
#
#  O script só age em arquivos .astro. Não mexe em .ts/.tsx/etc.
# ============================================================

import os
import re
import sys
from pathlib import Path

EXTS = {'.astro'}
IGNORE_DIRS = {
    'node_modules', '.git', 'dist', '.astro', '.output',
    '.vscode', '.idea', 'public', '.cache', '.pagefind'
}

# CASO 2: frontmatter válido no topo + imports órfãos + segundo ---
RE_ORPHAN_IMPORTS = re.compile(
    r'^---\s*\n'                         # abertura do frontmatter
    r'((?:[^\n]*\n)*?)'                  # conteúdo do frontmatter (lazy)
    r'---\s*\n'                          # fechamento do frontmatter
    r'((?:[ \t]*import\s+[^\n]*;\n)+)'   # imports órfãos (1 ou mais)
    r'---\s*\n'                          # segundo --- (órfão)
)

# CASO 4: imports órfãos + --- soltos no MEIO do corpo HTML (longe do
# frontmatter real). Padrão que aparece dentro de <body> por exemplo:
#   <body>
#       import Header from './Header.astro';   <- órfão
#   ---                                          <- órfão
#   <Header />
# Regex captura 1+ imports seguidos de --- em qualquer lugar do corpo.
RE_ORPHAN_IN_BODY = re.compile(
    r'((?:[ \t]*import\s+[^\n]*;\n)+)'   # 1 ou mais imports órfãos
    r'---[ \t]*(?:\n|$)'                 # --- de fechamento órfão
)


def fix_text(text: str) -> tuple:
    """
    Devolve (texto_corrigido, descricao_da_correcao).
    Se não precisar corrigir, devolve (text, '').
    """
    # CASO 1: arquivo não começa com ---
    if not text.startswith('---'):
        # Procura o primeiro --- em uma linha própria (até 50 linhas)
        lines = text.split('\n')
        for i, line in enumerate(lines[:50]):
            if line.strip() == '---':
                # Encontrou fechamento sem abertura. Adiciona --- no topo.
                new_text = '---\n' + text
                return new_text, 'adicionado "---" na linha 1 (abertura de frontmatter)'
        # Não achou --- — pode ser arquivo .astro só com HTML, sem frontmatter
        # (válido, embora raro). Não mexe.
        return text, ''

    # CASO 2: arquivo começa com --- mas tem imports órfãos depois
    # (com um segundo --- fechando os imports)
    m = RE_ORPHAN_IMPORTS.match(text)
    if m:
        frontmatter_content = m.group(1)
        orphan_imports = m.group(2)
        rest = text[m.end():]
        new_text = f'---\n{frontmatter_content}{orphan_imports}---\n{rest}'
        return new_text, 'imports órfãos mesclados de volta no frontmatter'

    # CASO 3 (NOVO): frontmatter íntegro, mas tem imports órfãos logo depois,
    # SEM um segundo --- fechando. Eles ficam soltos no corpo HTML.
    # Padrão:
    #   ---
    #   const foo = ...;
    #   ---
    #   import Header from './Header.astro';   <- órfão (vira texto)
    #   <Header />
    m = re.match(r'^(---\s*\n)((?:[^\n]*\n)*?)(---\s*\n)', text)
    if m:
        opening = m.group(1)
        frontmatter_content = m.group(2)
        closing = m.group(3)
        rest = text[m.end():]
        lines = rest.split('\n')

        # Coleta imports órfãos no início do rest (pulando linhas em branco iniciais)
        orphan_imports = []
        consumed = 0
        seen_import = False
        leading_blanks = 0
        for i, line in enumerate(lines):
            s = line.strip()
            if s == '':
                if seen_import:
                    # blank depois de imports — pára (preserva o resto)
                    break
                leading_blanks += 1
                consumed = i + 1
                continue
            if s.startswith('import ') or s.startswith('import\t'):
                orphan_imports.append(line)
                seen_import = True
                consumed = i + 1
                continue
            # Primeira linha não-import, não-blank — para
            break

        if orphan_imports:
            # Constroi novo frontmatter: conteúdo original + imports órfãos
            orphan_block = '\n'.join(orphan_imports) + '\n'
            new_frontmatter = opening + frontmatter_content + orphan_block + closing
            # Resto: linhas após os imports consumidos
            new_rest = '\n'.join(lines[consumed:])
            new_text = new_frontmatter + new_rest
            n = len(orphan_imports)
            return new_text, f'{n} import(s) órfão(s) movido(s) para dentro do frontmatter'

    # CASO 4 (NOVO): imports órfãos + --- soltos no MEIO do corpo HTML.
    # O frontmatter real já fechou, mas tem um "falso frontmatter" no meio
    # do body — aparece como texto visível na página renderizada.
    # Padrão: <body>... \n import X from ...; \n --- \n <Component />
    # Solução: remover o import órfão e o --- que o acompanha.
    # Mantém o resto (incluindo <Component />) — o import real já está no
    # frontmatter do topo.
    if text.startswith('---'):
        # Encontra o fechamento do frontmatter real
        lines = text.split('\n')
        closing_line = None
        for i in range(1, len(lines)):
            if lines[i].strip() == '---':
                closing_line = i
                break
        if closing_line is not None:
            # Reconstroi: frontmatter (até closing_line) + body (depois)
            frontmatter_part = '\n'.join(lines[:closing_line + 1]) + '\n'
            body_part = '\n'.join(lines[closing_line + 1:])

            # Aplica regex no body para remover imports órfãos + ---
            matches = RE_ORPHAN_IN_BODY.findall(body_part)
            if matches:
                new_body = RE_ORPHAN_IN_BODY.sub('', body_part)
                new_text = frontmatter_part + new_body
                n = len(matches)
                return new_text, f'{n} bloco(s) de imports órfãos + --- removidos do corpo HTML'

    return text, ''


def main():
    if len(sys.argv) < 2:
        print('USO: python3 fix_frontmatter.py /caminho/do/projeto [--apply]')
        sys.exit(1)

    root = Path(sys.argv[1]).resolve()
    apply = '--apply' in sys.argv

    if not root.exists():
        print(f'ERRO: pasta não encontrada: {root}')
        sys.exit(1)

    print('=' * 70)
    print(f'  FIX FRONTMATTER  —  projeto: {root}')
    print(f'  modo: {"APLICAR" if apply else "DRY-RUN (use --apply para gravar)"}')
    print('=' * 70)

    fixed = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        for fname in filenames:
            ext = os.path.splitext(fname)[1].lower()
            if ext not in EXTS:
                continue
            fpath = Path(dirpath) / fname
            try:
                text = fpath.read_text(encoding='utf-8', errors='replace')
            except Exception:
                continue

            new_text, desc = fix_text(text)
            if not desc:
                continue

            rel = fpath.relative_to(root)
            if not apply:
                print(f'  [DRY] {rel}: {desc}')
            else:
                fpath.write_text(new_text, encoding='utf-8')
                print(f'  [CORRIGIDO] {rel}: {desc}')
            fixed += 1

    print()
    print('=' * 70)
    print(f'  RESUMO: {fixed} arquivo(s) {"corrigido(s)" if apply else "a corrigir"}')
    if not apply and fixed > 0:
        print('  Rode novamente com --apply para aplicar as correções.')
    if apply and fixed > 0:
        print('  Agora rode migrate.py para aplicar as correções de BASE_URL.')
    print('=' * 70)


if __name__ == '__main__':
    main()
