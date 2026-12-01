#!/usr/bin/env python3
# ============================================================
#  diagnose.py — Escaneia o projeto Astro em busca de links
#                que vão quebrar no GitHub Pages.
# ============================================================
#
#  USO:
#     python3 diagnose.py /caminho/para/o/projeto
#     python3 diagnose.py .                # se já estiver na raiz do projeto
#
#  O que ele procura:
#    1) href="/algo"               -> link absoluto que ignora o base
#    2) src="/algo"                -> caminho de imagem/script absoluto
#    3) href={`/${...}`}           -> template literal montando link absoluto
#    4) window.location = '/...'   -> navegação JS hardcoded
#    5) fetch('/api/...')          -> chamada JS hardcoded
#    6) href="./algo"              -> link relativo (frágil, pode quebrar em subpastas)
#    7) Falta do helper path()     -> arquivos .astro que ainda usam
#                                      import.meta.env.BASE_URL na mão
#
#  Ele NÃO altera nada — apenas lista o que precisa ser corrigido.
# ============================================================

import os
import re
import sys
from pathlib import Path

# Extensões que vamos analisar
EXTS = {'.astro', '.tsx', '.ts', '.js', '.jsx', '.mjs', '.html', '.md', '.mdx'}

# Pastas a ignorar
IGNORE_DIRS = {
    'node_modules', '.git', 'dist', '.astro', '.output',
    '.vscode', '.idea', 'public', '.cache', '.pagefind'
}

# Padrões suspeitos — (descrição, regex)
PATTERNS = [
    (
        'Link absoluto href="/..."',
        re.compile(r'href\s*=\s*"/(?!//)[^"]+"')
    ),
    (
        'Imagem/script absoluto src="/..."',
        re.compile(r'<(?:img|script|link|source|video|audio)\b[^>]*\bsrc\s*=\s*"/(?!//)[^"]+"',
                   re.IGNORECASE)
    ),
    (
        'Link/link com href={`/${...}`}',
        re.compile(r'href\s*=\s*\{?\s*[`"\']/(?!/)[^`"\']*[`"\']\s*\}?')
    ),
    (
        'Template literal montando link: href={`/${...}`}',
        re.compile(r'href\s*=\s*\{\s*`/\$\{[^}]+\}[^`]*`\s*\}')
    ),
    (
        'JS: window.location = "/..."',
        re.compile(r'(?:window\.)?location(?:\.href)?\s*=\s*[\'"`]/(?!/)[^\'"`]+[\'"`]')
    ),
    (
        'JS: fetch("/...")',
        re.compile(r'fetch\s*\(\s*[\'"`]/(?!/)[^\'"`]+[\'"`]')
    ),
    (
        'Link relativo ./ (frágil em subpastas)',
        re.compile(r'href\s*=\s*"\./[^"]+"')
    ),
    (
        'import.meta.env.BASE_URL usado inline (deveria usar helper path())',
        re.compile(r'`\$\{import\.meta\.env\.BASE_URL\}')
    ),
    (
        'Concatenacao manual import.meta.env.BASE_URL + ...',
        re.compile(r'import\.meta\.env\.BASE_URL\s*\+\s*[\'"`]')
    ),
    (
        'Tag <a> com href="aneis" (sem barra e sem helper)',
        re.compile(r'<a\b[^>]*\bhref\s*=\s*"(?!/|#|https?|mailto|tel|{)(?!busca$)[$A-Za-z][^"]*"')
    ),
]


def scan_file(filepath: Path) -> list:
    """Lê o arquivo e devolve lista de (linha_n, linha, descricao)."""
    issues = []
    try:
        text = filepath.read_text(encoding='utf-8', errors='replace')
    except Exception:
        return issues

    for lineno, line in enumerate(text.splitlines(), start=1):
        for desc, pattern in PATTERNS:
            if pattern.search(line):
                issues.append((lineno, line.rstrip(), desc))
    return issues


def main():
    if len(sys.argv) < 2:
        print('USO: python3 diagnose.py /caminho/do/projeto')
        sys.exit(1)

    root = Path(sys.argv[1]).resolve()
    if not root.exists():
        print(f'ERRO: pasta não encontrada: {root}')
        sys.exit(1)

    print('=' * 70)
    print(f'  DIAGNÓSTICO — Projeto: {root}')
    print('=' * 70)

    total_issues = 0
    files_with_issues = 0

    for dirpath, dirnames, filenames in os.walk(root):
        # poda pastas ignoradas in-place
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]

        for fname in filenames:
            ext = os.path.splitext(fname)[1].lower()
            if ext not in EXTS:
                continue

            fpath = Path(dirpath) / fname
            rel = fpath.relative_to(root)
            issues = scan_file(fpath)

            if not issues:
                continue

            files_with_issues += 1
            print(f'\n--- {rel}  ({len(issues)} ocorrência(s)) ---')
            for lineno, line, desc in issues:
                total_issues += 1
                snippet = line.strip()
                if len(snippet) > 110:
                    snippet = snippet[:107] + '...'
                print(f'  L{lineno:>4}  [{desc}]')
                print(f'         {snippet}')

    print('\n' + '=' * 70)
    print(f'  RESUMO: {total_issues} ocorrência(s) em {files_with_issues} arquivo(s)')
    if total_issues == 0:
        print('  Projeto limpo! Nenhum padrão problemático detectado.')
    else:
        print('  Aplique o helper path() e/ou o script migrate.py para corrigir.')
    print('=' * 70)


if __name__ == '__main__':
    main()
