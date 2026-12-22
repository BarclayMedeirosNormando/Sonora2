"""Baixa musicas de artistas listados em um artistas.txt para a pasta Entrada, no formato do Sonora:
    Entrada\\<Artista>\\<Artista> - <Titulo>.mp3

Formato do arquivo (uma linha por artista; linhas vazias e as que comecam com # sao ignoradas):
    Artista | link
O link pode ser de canal, playlist ou video. Se for um link de BUSCA do YouTube (.../results?search_query=...),
o script usa so os primeiros resultados da busca (--busca-n, padrao 25): CONFIRA a previa antes de baixar.

Uso:
  py baixar_artistas.py                    -> PREVIA: lista o que seria baixado (nao baixa nada)
  py baixar_artistas.py --aplicar          -> baixa de verdade
  opcoes: --arquivo "C:\\caminho\\artistas.txt"   (padrao: artistas.txt na Area de Trabalho)
          --entrada "G:\\Meu Drive\\Musicas\\Entrada"
          --so "Louro Santos"              (so esse artista; pode repetir)
          --busca-n 25   --max-por-link 100
Filtros: so videos de 60 s a 10 min (evita clipes curtos, lives e coletaneas longas). Nao baixa duas vezes
(arquivo baixados_ids.txt ao lado deste script). Precisa de yt-dlp e ffmpeg instalados.
Depois de baixar: py mover_entrada.py (previa) e py mover_entrada.py --aplicar.
"""
import argparse, os, re, subprocess, sys
from pathlib import Path
from urllib.parse import urlparse, parse_qs

AQUI = Path(__file__).resolve().parent
ENTRADA = r"G:\Meu Drive\Musicas\Entrada"
ARQUIVO = Path(os.path.expanduser("~")) / "Desktop" / "artistas.txt"
FILTRO = "duration>60 & duration<600"
INVALIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def limpa(nome):
    return INVALIDOS.sub("", nome).strip(" .")


def ler_lista(caminho):
    itens = []
    for n, linha in enumerate(Path(caminho).read_text(encoding="utf-8-sig").splitlines(), 1):
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        if "|" not in linha:
            print(f"  linha {n} ignorada (use 'Artista | link'): {linha[:60]}")
            continue
        artista, link = (p.strip() for p in linha.split("|", 1))
        if artista and link.startswith("http"):
            itens.append((artista, link))
        else:
            print(f"  linha {n} ignorada (artista ou link invalido): {linha[:60]}")
    return itens


def alvo_ytdlp(artista, link, busca_n):
    """Devolve (endereco para o yt-dlp, quantos itens no maximo)."""
    u = urlparse(link)
    if u.path.rstrip("/").endswith("/results") and "search_query" in parse_qs(u.query):
        termo = parse_qs(u.query)["search_query"][0]
        return f"ytsearch{busca_n}:{termo}", busca_n
    return link, None


def comando(ytdlp, artista, alvo, limite, entrada, aplicar, arquivo_ids):
    pasta = Path(entrada) / limpa(artista)
    # tira "Artista - " do comeco do titulo do video para nao ficar "Artista - Artista - Titulo"
    cmd = [ytdlp, "--no-warnings", "--ignore-errors", "--windows-filenames",
           "--match-filter", FILTRO, "--download-archive", str(arquivo_ids),
           "--replace-in-metadata", "title", r"^\s*" + re.escape(artista) + r"\s*[-–—:]\s*", "",
           "--replace-in-metadata", "title", r"\s*[\(\[](clipe |v[ií]deo |áudio |audio )?oficial[\)\]]", ""]
    if limite:
        cmd += ["--playlist-end", str(limite)]
    if aplicar:
        pasta.mkdir(parents=True, exist_ok=True)
        cmd += ["-x", "--audio-format", "mp3", "--audio-quality", "0",
                "-o", str(pasta / (limpa(artista) + " - %(title)s.%(ext)s"))]
    else:
        cmd += ["--simulate", "--print", "  %(title)s  |  %(uploader)s  |  %(duration_string)s"]
    cmd.append(alvo)
    return cmd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arquivo", default=str(ARQUIVO))
    ap.add_argument("--entrada", default=ENTRADA)
    ap.add_argument("--so", action="append", default=[])
    ap.add_argument("--busca-n", type=int, default=25)
    ap.add_argument("--max-por-link", type=int, default=100)
    ap.add_argument("--yt-dlp", dest="ytdlp", default="yt-dlp")
    ap.add_argument("--aplicar", action="store_true")
    a = ap.parse_args()

    if not Path(a.arquivo).is_file():
        sys.exit(f"Arquivo nao encontrado: {a.arquivo}\nUse --arquivo \"caminho\\artistas.txt\"")
    itens = ler_lista(a.arquivo)
    if a.so:
        alvos = {s.casefold() for s in a.so}
        itens = [i for i in itens if i[0].casefold() in alvos]
    if not itens:
        sys.exit("Nenhum artista para processar.")
    if a.aplicar and not Path(a.entrada).is_dir():
        sys.exit(f"Pasta Entrada nao encontrada: {a.entrada} (o Google Drive para computador esta aberto?)")

    ids = AQUI / "baixados_ids.txt"
    print(("BAIXANDO" if a.aplicar else "PREVIA (nada sera baixado)") + f": {len(itens)} artista(s)\n")
    for artista, link in itens:
        alvo, limite = alvo_ytdlp(artista, link, a.busca_n)
        limite = limite or a.max_por_link
        print(f"== {artista}  ({'busca' if alvo.startswith('ytsearch') else 'link'})")
        try:
            subprocess.run(comando(a.ytdlp, artista, alvo, limite, a.entrada, a.aplicar, ids), check=False)
        except FileNotFoundError:
            sys.exit("yt-dlp nao encontrado. Instale (pip install yt-dlp) ou use --yt-dlp \"caminho\\yt-dlp.exe\".")
    if a.aplicar:
        print("\nPronto. Proximo passo: py mover_entrada.py  (previa)  e  py mover_entrada.py --aplicar")
    else:
        print("\nSe a previa estiver certa, rode de novo com --aplicar.")


if __name__ == "__main__":
    main()
