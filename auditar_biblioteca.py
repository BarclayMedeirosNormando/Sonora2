#!/usr/bin/env python3
"""Auditoria da biblioteca do Sonora. SO LE: nao move, nao renomeia, nao apaga nada.

Uso:
  py auditar_biblioteca.py                         (biblioteca padrao: Entrada_Organizada)
  py auditar_biblioteca.py "G:\\outra\\pasta"       (outra pasta)
  py auditar_biblioteca.py --minimo 45             (considera curta a musica com menos de 45 s; padrao 60)

Gera, na pasta auditoria\\ (abra no Excel):
  musicas_curtas.csv       musicas com menos de 1 minuto
  artista_divergente.csv   arquivo cujo artista no NOME e diferente da pasta onde ele esta
  artistas_parecidos.csv   pastas de artista com nomes quase iguais (provavel duplicata / erro de grafia)
  artistas_suspeitos.csv   pastas com nome estranho (VEVO, Topic, www, so numeros...) ou com 1-2 musicas

Para nao baixar a biblioteca inteira do Drive, so abre o arquivo para medir a duracao quando ele e
pequeno (menos de --limite-mb, padrao 3 MB; um MP3 de 60 s tem no maximo ~2,4 MB). Precisa de:
  py -m pip install mutagen
"""
import argparse
import csv
import difflib
import os
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

try:
    import mutagen  # type: ignore
except ImportError:
    mutagen = None

PADRAO = r"G:\Meu Drive\Musicas\Entrada_Organizada"
EXT = {".mp3", ".m4a", ".flac", ".wav", ".ogg", ".opus", ".aac"}
SUSPEITO = re.compile(
    r"\b(vevo|official|oficial|topic|www|lyrics|letra|full album|download|unknown|desconhecido|various|varios)\b"
    r"|\.com\b|\.br\b|^\d+$",
    re.I,
)


def norm(txt):
    """Compara nomes sem maiuscula, acento, 'the', pontuacao e espacos."""
    txt = unicodedata.normalize("NFKD", txt)
    txt = "".join(c for c in txt if not unicodedata.combining(c)).casefold()
    txt = re.sub(r"^the\s+", "", txt)
    txt = txt.replace("&", " e ")
    return re.sub(r"[^a-z0-9]+", "", txt)


def artista_do_nome(stem):
    """'Artista - Titulo' -> 'Artista' (ignora numero de faixa no comeco). None se nao houver ' - '."""
    partes = [p.strip() for p in stem.split(" - ")]
    if len(partes) < 2:
        return None
    if re.fullmatch(r"\d{1,3}", partes[0]) and len(partes) >= 3:
        return partes[1]
    return partes[0]


def duracao(caminho, tamanho):
    """Devolve (segundos, 'lida'|'estimada')."""
    if mutagen is not None:
        try:
            f = mutagen.File(str(caminho))
            if f is not None and f.info is not None and f.info.length:
                return float(f.info.length), "lida"
        except Exception:
            pass
    return tamanho * 8 / 192000.0, "estimada"  # chute: 192 kbps


def gravar(caminho, cabecalho, linhas):
    with open(caminho, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(cabecalho)
        w.writerows(linhas)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pasta", nargs="?", default=PADRAO)
    ap.add_argument("--minimo", type=float, default=60.0, help="segundos (padrao 60)")
    ap.add_argument("--limite-mb", type=float, default=3.0, help="so mede a duracao de arquivos menores que isso")
    ap.add_argument("--saida", default=str(Path(__file__).resolve().parent / "auditoria"))
    a = ap.parse_args()

    raiz = Path(a.pasta)
    if not raiz.is_dir():
        sys.exit(f"Pasta nao encontrada: {raiz}")
    if mutagen is None:
        print("AVISO: mutagen nao instalado; duracoes serao ESTIMADAS pelo tamanho. "
              "Instale com:  py -m pip install mutagen\n")
    saida = Path(a.saida)
    saida.mkdir(parents=True, exist_ok=True)

    por_artista = defaultdict(int)   # pasta -> quantidade de musicas
    divergentes, curtas = [], []
    limite_bytes = int(a.limite_mb * 1024 * 1024)
    total = 0

    pastas = sorted(p for p in raiz.iterdir() if p.is_dir() and not p.name.startswith("_"))
    for i, pasta in enumerate(pastas, 1):
        for dirpath, _, arquivos in os.walk(pasta):
            for nome in arquivos:
                ext = os.path.splitext(nome)[1].lower()
                if ext not in EXT:
                    continue
                total += 1
                por_artista[pasta.name] += 1
                caminho = Path(dirpath) / nome
                rel = str(caminho.relative_to(raiz))
                try:
                    tam = caminho.stat().st_size
                except OSError:
                    continue
                # 1) artista do nome x pasta
                nome_art = artista_do_nome(os.path.splitext(nome)[0])
                if nome_art is None:
                    divergentes.append([rel, pasta.name, "(sem 'Artista - ' no nome)", ""])
                else:
                    kn, kp = norm(nome_art), norm(pasta.name)
                    if kn and kp and kn != kp and kn not in kp and kp not in kn:
                        divergentes.append([rel, pasta.name, nome_art, ""])
                # 2) curtas (so mede os pequenos)
                if tam < limite_bytes:
                    seg, como = duracao(caminho, tam)
                    if seg < a.minimo:
                        curtas.append([rel, pasta.name, round(seg), como, round(tam / 1048576, 2)])
        if i % 200 == 0:
            print(f"  ... {i}/{len(pastas)} pastas de artista")

    # 3) pastas parecidas
    chaves = {p: norm(p) for p in por_artista}
    parecidos, vistos = [], set()
    grupos = defaultdict(list)
    for p, k in chaves.items():
        grupos[k].append(p)
    for k, nomes in grupos.items():            # mesmo nome, so muda maiuscula/acento/pontuacao
        if len(nomes) > 1:
            nomes.sort()
            for outro in nomes[1:]:
                parecidos.append([nomes[0], por_artista[nomes[0]], outro, por_artista[outro], "igual (grafia)", ""])
                vistos.add(frozenset((nomes[0], outro)))
    por_inicio = defaultdict(list)
    for p, k in chaves.items():
        if k:
            por_inicio[k[:2]].append(p)
    for lista in por_inicio.values():
        lista.sort()
        for x in range(len(lista)):
            for y in range(x + 1, len(lista)):
                p, q = lista[x], lista[y]
                if frozenset((p, q)) in vistos:
                    continue
                kp, kq = chaves[p], chaves[q]
                if kp == kq or min(len(kp), len(kq)) < 5:
                    continue
                if abs(len(kp) - len(kq)) <= 3 and difflib.SequenceMatcher(None, kp, kq).ratio() >= 0.88:
                    parecidos.append([p, por_artista[p], q, por_artista[q], "parecido", ""])

    # 4) suspeitos
    suspeitos = []
    for p, n in sorted(por_artista.items()):
        motivos = []
        if SUSPEITO.search(p):
            motivos.append("nome estranho")
        if n <= 2:
            motivos.append(f"so {n} musica(s)")
        if motivos:
            suspeitos.append([p, n, "; ".join(motivos)])

    gravar(saida / "musicas_curtas.csv",
           ["arquivo", "pasta_artista", "segundos", "duracao", "tamanho_mb"], sorted(curtas, key=lambda r: r[2]))
    gravar(saida / "artista_divergente.csv",
           ["arquivo", "pasta_artista", "artista_no_nome", "artista_correto (preencha)"], sorted(divergentes))
    gravar(saida / "artistas_parecidos.csv",
           ["pasta_a", "musicas_a", "pasta_b", "musicas_b", "motivo", "unir_em (preencha)"], parecidos)
    gravar(saida / "artistas_suspeitos.csv", ["pasta_artista", "musicas", "motivo"], suspeitos)

    print(f"\nBiblioteca: {raiz}")
    print(f"  {len(por_artista)} artistas, {total} musicas")
    print(f"  {len(curtas):>6}  musicas com menos de {a.minimo:.0f} s        -> auditoria\\musicas_curtas.csv")
    print(f"  {len(divergentes):>6}  arquivos com artista diferente da pasta -> auditoria\\artista_divergente.csv")
    print(f"  {len(parecidos):>6}  pares de pastas parecidas              -> auditoria\\artistas_parecidos.csv")
    print(f"  {len(suspeitos):>6}  pastas suspeitas                       -> auditoria\\artistas_suspeitos.csv")
    print("\nNada foi alterado. Abra os CSVs no Excel e confira antes de corrigir.")


if __name__ == "__main__":
    main()
