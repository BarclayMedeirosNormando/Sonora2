#!/usr/bin/env python3
"""Tira da biblioteca as musicas curtas (< 1 min) e os arquivos vazios, SEM apagar nada.

Usa a lista gerada por auditar_biblioteca.py (auditoria\\musicas_curtas.csv).

Uso:
  py mover_curtas.py                 (so MOSTRA o que seria movido)
  py mover_curtas.py --aplicar       (move de verdade)
  py mover_curtas.py --desfazer      (devolve tudo da ultima rodada)
  py mover_curtas.py --manter "Beyonce,Lady Gaga"   (nao mexe nas musicas desses artistas)
  py mover_curtas.py --minimo 30     (so move as com menos de 30 s)

Para onde vai:
  <pasta de musicas>\\_Curtas\\<Artista>\\arquivo.mp3      musicas curtas
  <pasta de musicas>\\_Vazios\\<Artista>\\arquivo.mp3      arquivos de 0 MB (baixar de novo depois)
A pasta _Curtas fica FORA da biblioteca (Entrada_Organizada), entao o app e a radio nao a veem.
Para devolver uma musica, mova o arquivo de volta para a pasta do artista. Grava mover_curtas_log.csv.
"""
import argparse
import csv
import shutil
import sys
from datetime import datetime
from pathlib import Path

BIBLIOTECA = Path(r"G:\Meu Drive\Musicas\Entrada_Organizada")
LOG = Path(__file__).with_name("mover_curtas_log.csv")
CSV_CURTAS = Path(__file__).with_name("auditoria") / "musicas_curtas.csv"


def livre(destino: Path) -> Path:
    if not destino.exists():
        return destino
    for n in range(2, 1000):
        alt = destino.with_name(f"{destino.stem} ({n}){destino.suffix}")
        if not alt.exists():
            return alt
    raise RuntimeError(f"sem nome livre para {destino}")


def desfazer():
    if not LOG.exists():
        sys.exit("Nada para desfazer (mover_curtas_log.csv nao existe).")
    with open(LOG, newline="", encoding="utf-8-sig") as f:
        linhas = list(csv.DictReader(f, delimiter=";"))
    feitas = 0
    for r in reversed(linhas):
        origem, atual = Path(r["origem"]), Path(r["destino"])
        if not atual.exists():
            print(f"  nao achei: {atual}")
            continue
        origem.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(atual), str(livre(origem)))
        feitas += 1
    LOG.rename(LOG.with_name(f"mover_curtas_log_desfeito_{datetime.now():%Y%m%d_%H%M%S}.csv"))
    print(f"Devolvidas {feitas} musicas para a biblioteca. Rode atualizar_musicas.ps1 para o catalogo voltar.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--biblioteca", default=str(BIBLIOTECA))
    ap.add_argument("--csv", default=str(CSV_CURTAS))
    ap.add_argument("--minimo", type=float, default=60.0)
    ap.add_argument("--manter", default="", help="artistas (pastas) a NAO mexer, separados por virgula")
    ap.add_argument("--aplicar", action="store_true")
    ap.add_argument("--desfazer", action="store_true")
    a = ap.parse_args()
    if a.desfazer:
        return desfazer()

    bib = Path(a.biblioteca)
    base = bib.parent
    manter = {x.strip().casefold() for x in a.manter.split(",") if x.strip()}
    csv_curtas = Path(a.csv)
    if not csv_curtas.exists():
        sys.exit("Falta auditoria\\musicas_curtas.csv. Rode primeiro: py auditar_biblioteca.py")
    with open(csv_curtas, newline="", encoding="utf-8-sig") as f:
        linhas = list(csv.DictReader(f, delimiter=";"))

    plano, vazios, ignorados = [], 0, 0
    for r in linhas:
        rel = Path(r["arquivo"].replace("\\", "/"))
        artista = r["pasta_artista"]
        origem = bib / rel
        if artista.casefold() in manter or float(r["segundos"]) >= a.minimo:
            ignorados += 1
            continue
        if not origem.exists():
            continue
        vazio = origem.stat().st_size < 10 * 1024  # < 10 KB: nao e musica de verdade
        pasta = "_Vazios" if vazio else "_Curtas"
        vazios += vazio
        plano.append((origem, base / pasta / artista / rel.name, pasta))

    print(f"Biblioteca: {bib}")
    print(f"  {len(plano) - vazios} musicas curtas -> _Curtas")
    print(f"  {vazios} arquivos vazios      -> _Vazios (baixar de novo)")
    if ignorados:
        print(f"  {ignorados} mantidas (artista em --manter ou acima do minimo)")
    for o, d, _ in plano[:15]:
        print("   ", o.relative_to(bib))
    if len(plano) > 15:
        print(f"    ... e mais {len(plano) - 15}")
    if not a.aplicar:
        print("\nNada foi movido. Para mover de verdade: py mover_curtas.py --aplicar")
        return
    if not plano:
        return

    novo = not LOG.exists()
    with open(LOG, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        if novo:
            w.writerow(["quando", "origem", "destino"])
        for o, d, _ in plano:
            d.parent.mkdir(parents=True, exist_ok=True)
            final = livre(d)
            shutil.move(str(o), str(final))
            w.writerow([datetime.now().isoformat(timespec="seconds"), str(o), str(final)])
    print(f"\nMovidas {len(plano)} musicas. Para voltar atras: py mover_curtas.py --desfazer")
    print("Depois rode .\\atualizar_musicas.ps1 para o catalogo e o app refletirem.")


if __name__ == "__main__":
    main()
