#!/usr/bin/env python3
# ============================================================
#  check_frontmatter.py — Mostra a estrutura do frontmatter
#  de cada arquivo .astro do projeto.
# ============================================================
#
#  USO:
#     python3 check_frontmatter.py /caminho/do/projeto
#
#  Para cada arquivo .astro, mostra:
#    - Linha onde abre o --- (ou "SEM ABERTURA")
#    - Linha onde fecha o --- (ou "SEM FECHAMENTO")
#    - Quantas linhas tem o frontmatter
#    - As 3 primeiras linhas do arquivo (para contexto)
#
#  Útil para diagnosticar:
#    - Arquivos sem --- de abertura
#    - Arquivos sem --- de fechamento
#    - Frontmatter muito grande (suspeito)
#    - Arquivos sem frontmatter nenhum
# ============================================================

import os
import sys
from pathlib import Path

EXTS = {'.astro'}
IGNORE_DIRS = {
    'node_modules', '.git', 'dist', '.astro', '.output',
    '.vscode', '.idea', 'public', '.cache', '.pagefind'
}


def find_frontmatter(text: str):
    """Devolve (linha_abertura, linha_fechamento) ou (None, None).
    Linhas são 1-indexed. Se não há abertura, devolve (None, None).
    Se há abertura mas não fechamento, devolve (linha_abertura, None)."""
    lines = text.split('\n')
    if not lines or lines[0].strip() != '---':
        return None, None
    opening_line = 1
    # Procura o próximo --- a partir da linha 2
    for i in range(1, len(lines)):
        if lines[i].strip() == '---':
            return opening_line, i + 1
    return opening_line, None


def main():
    if len(sys.argv) < 2:
        print('USO: python3 check_frontmatter.py /caminho/do/projeto')
        sys.exit(1)

    root = Path(sys.argv[1]).resolve()
    if not root.exists():
        print(f'ERRO: pasta não encontrada: {root}')
        sys.exit(1)

    print('=' * 80)
    print(f'  CHECK FRONTMATTER  —  projeto: {root}')
    print('=' * 80)
    print(f'{"ARQUIVO":<50} {"ABERTURA":<10} {"FECHAMENTO":<12} {"TAMANHO":<8}')
    print('-' * 80)

    problems = []
    total_files = 0

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        for fname in sorted(filenames):
            ext = os.path.splitext(fname)[1].lower()
            if ext not in EXTS:
                continue
            fpath = Path(dirpath) / fname
            rel = str(fpath.relative_to(root))
            try:
                text = fpath.read_text(encoding='utf-8', errors='replace')
            except Exception:
                continue

            total_files += 1
            open_line, close_line = find_frontmatter(text)

            if open_line is None:
                # Sem frontmatter — talvez seja .astro só com HTML (raro)
                status_open = 'NÃO TEM'
                status_close = '-'
                size_str = '-'
                # Flag problema apenas se o arquivo tem imports no topo
                # (provável frontmatter quebrado)
                first_lines = text.split('\n')[:5]
                if any(l.strip().startswith('import ') for l in first_lines):
                    problems.append((rel, 'sem --- de abertura mas tem imports no topo'))
            elif close_line is None:
                status_open = f'L{open_line}'
                status_close = 'FALTANDO'
                size_str = '?'
                problems.append((rel, f'--- abre na L{open_line} mas nunca fecha'))
            else:
                status_open = f'L{open_line}'
                status_close = f'L{close_line}'
                size_str = str(close_line - open_line - 1)
                # Flag se frontmatter for suspeitosamente grande (>60 linhas)
                if close_line - open_line > 60:
                    problems.append((rel, f'frontmatter muito grande ({size_str} linhas)'))

            print(f'{rel:<50} {status_open:<10} {status_close:<12} {size_str:<8}')

    print('-' * 80)
    print(f'Total: {total_files} arquivo(s) .astro')
    if problems:
        print(f'\n*** {len(problems)} ARQUIVO(S) COM PROBLEMA ***')
        for rel, desc in problems:
            print(f'  - {rel}: {desc}')
    else:
        print('\nNenhum problema estrutural detectado.')
    print('=' * 80)


if __name__ == '__main__':
    main()
