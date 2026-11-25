#!/usr/bin/env python3
"""Pre-loads local PDFs into a copy of the empty report shell.

Reads every *.pdf under the source folder, encodes it as base64 and injects the
resulting state object into the #APP_DATA block of relatorio_isometricos.html,
producing relatorio_isometricos_inicial.html.

Usage:
    python preload_isometricos.py [--src FOLDER] [--motor FILE] [--out FILE] [--no-recursive]

PDF bytes are streamed straight to disk; file contents are never decoded or
inspected beyond the page count.
"""

import argparse
import base64
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from pypdf import PdfReader

HERE = Path(__file__).resolve().parent
MARKER = '<script type="application/json" id="APP_DATA">'
CHUNK = 3 * 65536  # multiple of 3 keeps base64 chunks self-contained


def js_safe(text: str) -> str:
    """Keep a JSON fragment from closing the surrounding <script> tag."""
    return re.sub(r"</script", lambda m: "<\\/" + m.group(0)[2:], text, flags=re.IGNORECASE)


def dump(obj) -> str:
    return js_safe(json.dumps(obj, ensure_ascii=False))


def find_pdfs(src: Path, recursive: bool) -> list[Path]:
    it = src.rglob("*") if recursive else src.glob("*")
    found = []
    for p in it:
        if not p.is_file() or p.suffix.lower() != ".pdf":
            continue
        if p.name.startswith(("~$", ".")) or p.name.lower().endswith(".tmp"):
            continue
        if any(part.startswith(".") for part in p.relative_to(src).parts[:-1]):
            continue
        found.append(p)
    # ordem alfabética pelo nome do arquivo, com o caminho como desempate
    found.sort(key=lambda p: (p.name.lower(), str(p).lower()))
    return found


def page_count(path: Path) -> int:
    return len(PdfReader(str(path), strict=False).pages)


def build(src: Path, motor: Path, out: Path, recursive: bool) -> None:
    shell = motor.read_text(encoding="utf-8")
    head, sep, rest = shell.partition(MARKER)
    if not sep:
        sys.exit(f"Bloco #APP_DATA não encontrado em {motor}")
    _, _, tail = rest.partition("</script>")

    pdfs = find_pdfs(src, recursive)
    if not pdfs:
        sys.exit(f"Nenhum PDF encontrado em {src}")

    total_pages = 0
    with out.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(head)
        fh.write(sep)
        fh.write('{"versao":1,"projeto":')
        fh.write(dump({
            "nome": src.name,
            "cliente": "",
            "atualizadoEm": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        }))
        fh.write(',"documentos":[')

        for i, path in enumerate(pdfs, start=1):
            doc_id = f"doc-{i:03d}"
            pages = page_count(path)
            total_pages += pages
            print(f"[{i}/{len(pdfs)}] {path.name} — {pages} pág.", flush=True)

            if i > 1:
                fh.write(",")
            fh.write('{"id":' + dump(doc_id))
            fh.write(',"arquivo":' + dump(path.name))
            fh.write(',"pdfBase64":"')
            with path.open("rb") as src_fh:
                while True:
                    block = src_fh.read(CHUNK)
                    if not block:
                        break
                    fh.write(base64.b64encode(block).decode("ascii"))
            fh.write('","paginas":')

            stem = path.stem
            fh.write(dump([
                {
                    "id": f"{doc_id}-p{n}",
                    "pagina": n,
                    "tag": stem if pages == 1 else f"{stem} — FL {n:02d}",
                    "totalSoldas": 0,
                    "soldas": [],
                }
                for n in range(1, pages + 1)
            ]))
            fh.write("}")

        fh.write("]}")
        fh.write("</script>")
        fh.write(tail)

    size = out.stat().st_size
    print(f"\nPDFs processados : {len(pdfs)}")
    print(f"Total de páginas : {total_pages}")
    print(f"Arquivo gerado   : {out}")
    print(f"Tamanho final    : {size / 1048576:.1f} MB")
    if size > 50 * 1048576:
        print("AVISO: acima de 50 MB — a abertura no navegador pode ficar lenta.")


def self_check() -> None:
    assert js_safe('{"a":"</script>"}') == '{"a":"<\\/script>"}'
    assert dump("x</SCRIPT") == '"x<\\/SCRIPT"'
    assert dump("ção") == '"ção"'
    print("self-check ok")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", type=Path, default=HERE, help="pasta com os PDFs")
    ap.add_argument("--motor", type=Path, default=HERE / "relatorio_isometricos.html")
    ap.add_argument("--out", type=Path, default=HERE / "relatorio_isometricos_inicial.html")
    ap.add_argument("--no-recursive", action="store_true", help="não varrer subpastas")
    ap.add_argument("--self-check", action="store_true", help="roda a verificação de escape e sai")
    a = ap.parse_args()

    if a.self_check:
        self_check()
        return
    build(a.src.resolve(), a.motor.resolve(), a.out.resolve(), not a.no_recursive)


if __name__ == "__main__":
    main()
