"""Baixa musicas de artistas listados em um artistas.txt para a pasta Entrada, no formato do Sonora:
    Entrada\\<Artista>\\<Artista> - <Titulo>.mp3

Formato do arquivo: so o NOME do artista (busca no YouTube Music) ou  Artista | link  (uma linha por artista; linhas vazias e as que comecam com # sao ignoradas):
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
import argparse, os, re, subprocess, sys, tempfile, unicodedata
from pathlib import Path
from urllib.parse import urlparse, parse_qs, quote_plus

AQUI = Path(__file__).resolve().parent
ENTRADA = r"G:\Meu Drive\Musicas\Entrada"
ARQUIVO = Path(os.path.expanduser("~")) / "Desktop" / "artistas.txt"
FILTRO = "duration>60 & duration<600"
INVALIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
# titulos que nao sao a musica de estudio: ao vivo, ensaio, entrevista, demo, remix, karaoke etc.
TITULO_LIXO = re.compile(
    r"\b(live|ao vivo|take \d+|interview|entrevista|demo|rehearsal|ensaio|remix|karaoke|playback|"
    r"instrumental|broadcast|outtake|alternate|alternative version|session|bootleg|tribute|cover|"
    r"happy birthday|soundcheck|medley|megamix|speech|commentary)\b", re.I)


def limpa(nome):
    return INVALIDOS.sub("", nome).strip(" .")


def ler_lista(caminho):
    itens = []
    for n, linha in enumerate(Path(caminho).read_text(encoding="utf-8-sig").splitlines(), 1):
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        if "|" not in linha:
            itens.append((linha.strip(), ""))      # so o nome: busca no YouTube Music
            continue
        artista, link = (p.strip() for p in linha.split("|", 1))
        if artista and not link:
            itens.append((artista, ""))
        elif artista and link.startswith("http"):
            itens.append((artista, link))
        else:
            print(f"  linha {n} ignorada (artista ou link invalido): {linha[:60]}")
    return itens


def norm(txt):
    txt = unicodedata.normalize("NFKD", txt)
    txt = "".join(c for c in txt if not unicodedata.combining(c)).casefold()
    return re.sub(r"[^a-z0-9]+", "", txt)


ABAS = ("videos", "releases", "playlists", "streams", "shorts", "featured", "albums", "podcasts")
CANAL = re.compile(r"^/(channel/[^/]+|@[^/]+|c/[^/]+|user/[^/]+)/?$")


def normalizar_link(link):
    """music.youtube.com vira www.youtube.com (o yt-dlp trata os dois, mas as abas do canal so existem no www)."""
    u = urlparse(link)
    if u.netloc.endswith("music.youtube.com"):
        return u._replace(netloc="www.youtube.com").geturl()
    return link


def vazio(ytdlp, alvo):
    """True se o alvo nao lista nenhum item (rapido: so o 1o)."""
    try:
        r = subprocess.run([ytdlp, "--no-warnings", "-q", "--ignore-errors", "--flat-playlist", "--playlist-end", "1",
                            "--print", "%(id)s", alvo], capture_output=True, text=True, encoding="utf-8", errors="replace")
        return not r.stdout.strip()
    except FileNotFoundError:
        sys.exit("yt-dlp nao encontrado. Instale (pip install yt-dlp) ou use --yt-dlp \"caminho\\yt-dlp.exe\".")


def alvo_ytdlp(artista, link, busca_n, ytdlp="yt-dlp"):
    """Devolve (endereco para o yt-dlp, quantos itens no maximo, descricao).
    Aceita video, playlist, album, busca e canal (inclusive canal 'Topic' do YouTube Music, que so tem a aba Lancamentos)."""
    if not link:
        busca = f"https://music.youtube.com/search?q={quote_plus(artista)}#songs"
        return busca, 40, "busca no YouTube Music: so musicas desse artista (as 40 primeiras)", "ARTISTA"
    link = normalizar_link(link)
    u = urlparse(link)
    if u.path.rstrip("/").endswith("/results") and "search_query" in parse_qs(u.query):
        termo = parse_qs(u.query)["search_query"][0]
        return f"ytsearch{busca_n}:{termo}", busca_n, "busca", ""
    if CANAL.match(u.path):
        base = u._replace(query="", fragment="").geturl().rstrip("/")
        for aba in ("videos", "releases", "playlists"):
            if not vazio(ytdlp, f"{base}/{aba}"):
                return f"{base}/{aba}", None, f"canal, aba {aba}", ""
        # canal "Topic" do YouTube Music: nao tem abas. Busca as musicas do artista no YouTube Music e fica so com
        # as que pertencem a ESTE canal (channel_id igual), para nao trazer musica de outro artista.
        m = re.match(r"^/channel/(UC[\w-]+)", u.path)
        if m:
            busca = f"https://music.youtube.com/search?q={quote_plus(artista)}#songs"
            return busca, None, "canal sem abas: busca no YouTube Music, so musicas deste canal", f"channel_id = {m.group(1)}"
        return base, None, "canal (nada achado nas abas)", ""
    return link, None, "link", ""


def musicas_que_ja_tenho(artista, entrada):
    """Nomes (normalizados) das musicas que ja existem em Entrada_Organizada\\<artista> e Entrada\\<artista>."""
    chaves, titulos = set(), set()
    raizes = [Path(entrada), Path(entrada).parent / "Entrada_Organizada"]
    alvo = norm(artista)
    for raiz in raizes:
        try:
            pastas = [p for p in raiz.iterdir() if p.is_dir() and norm(p.name) == alvo]
        except OSError:
            continue
        for pasta in pastas:
            for dirpath, _, nomes in os.walk(pasta):
                for nome in nomes:
                    stem, ext = os.path.splitext(nome)
                    if ext.lower() not in (".mp3", ".m4a", ".flac", ".wav", ".ogg", ".opus", ".aac"):
                        continue
                    chaves.add(norm(stem))
                    partes = stem.split(" - ", 1)
                    if len(partes) == 2:
                        titulos.add(norm(partes[1]))
    return chaves, titulos


def listar(ytdlp, artista, alvo, limite, extra=""):
    """Lista (id, titulo) do alvo ja com o filtro de duracao e o titulo limpo (nada e baixado)."""
    cmd = base_cmd(ytdlp, artista, None, "" if extra == "ARTISTA" else extra)
    if limite:
        cmd += ["--playlist-end", str(limite)]
    cmd += ["--simulate", "--print", "%(id)s\t%(title)s\t%(artist)s\t%(uploader)s", alvo]
    achados, vistos = [], set()
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        sys.exit("yt-dlp nao encontrado. Instale (pip install yt-dlp) ou use --yt-dlp \"caminho\\yt-dlp.exe\".")
    print("  verificando as musicas (pode levar varios minutos; cada uma aparece aqui quando passa no filtro)...", flush=True)
    for linha in p.stdout:
        if "\t" not in linha:
            continue
        campos = linha.rstrip("\r\n").split("\t")
        vid, titulo = campos[0].strip(), campos[1].strip()
        if extra == "ARTISTA":
            donos = norm(" ".join(campos[2:]))
            if norm(artista) not in donos:
                continue            # musica de outro artista que apareceu na busca
        if TITULO_LIXO.search(titulo):
            continue                # ao vivo, take, entrevista, demo, remix etc.
        if vid and vid not in vistos:
            vistos.add(vid)
            achados.append((vid, titulo))
            print(f"    . {titulo}", flush=True)
    p.wait()
    return achados


def base_cmd(ytdlp, artista, arquivo_ids, extra=""):
    # tira "Artista - " do comeco do titulo do video para nao ficar "Artista - Artista - Titulo"
    cmd = [ytdlp, "--no-warnings", "--ignore-errors", "--windows-filenames", "--match-filter", FILTRO + (" & " + extra if extra else "")]
    if arquivo_ids:
        cmd += ["--download-archive", str(arquivo_ids)]
    cmd += ["--replace-in-metadata", "title", r"^\s*" + re.escape(artista) + r"\s*[-–—:]\s*", "",
            "--replace-in-metadata", "title", r"\s*[\(\[](clipe |v[ií]deo |áudio |audio )?oficial[\)\]]", ""]
    return cmd


def baixar_ids(ytdlp, artista, ids_novos, entrada, arquivo_ids):
    pasta = Path(entrada) / limpa(artista)
    pasta.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write("\n".join(f"https://www.youtube.com/watch?v={i}" for i in ids_novos))
        lista = f.name
    try:
        cmd = base_cmd(ytdlp, artista, arquivo_ids) + ["-x", "--audio-format", "mp3", "--audio-quality", "0",
               "-o", str(pasta / (limpa(artista) + " - %(title)s.%(ext)s")), "-a", lista]
        subprocess.run(cmd, check=False)
    finally:
        try:
            os.unlink(lista)
        except OSError:
            pass


def marcar_no_arquivo(arquivo_ids, ids):
    """Marca como 'ja visto' (nao tenta de novo) musicas que ja estao na biblioteca."""
    if not ids:
        return
    ja = set()
    try:
        ja = {l.strip() for l in Path(arquivo_ids).read_text(encoding="utf-8").splitlines()}
    except OSError:
        pass
    novos = [f"youtube {i}" for i in ids if f"youtube {i}" not in ja]
    if novos:
        with open(arquivo_ids, "a", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(novos) + "\n")


def ja_baixados(arquivo_ids):
    try:
        return {l.split(" ", 1)[1].strip() for l in Path(arquivo_ids).read_text(encoding="utf-8").splitlines() if " " in l}
    except OSError:
        return set()


def main():
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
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
    ja_vistos = ja_baixados(ids)
    for artista, link in itens:
        alvo, limite, desc, extra = alvo_ytdlp(artista, link, a.busca_n, a.ytdlp)
        limite = limite or a.max_por_link
        print(f"== {artista}  ({desc})", flush=True)
        achados = listar(a.ytdlp, artista, alvo, limite, extra)
        chaves, titulos = musicas_que_ja_tenho(artista, a.entrada)
        novos, tem, arquivo_ja = [], [], []
        for vid, titulo in achados:
            if vid in ja_vistos:
                arquivo_ja.append(titulo)
            elif norm(f"{artista} - {titulo}") in chaves or norm(titulo) in titulos:
                tem.append((vid, titulo))
            else:
                novos.append((vid, titulo))
        for v, t in novos:
            print(f"  NOVA      {t}   https://music.youtube.com/watch?v={v}")
        for _, t in tem:
            print(f"  ja tenho  {t}")
        print(f"  -> {len(novos)} novas, {len(tem)} ja na biblioteca, {len(arquivo_ja)} ja baixadas antes "
              f"(de {len(achados)} achadas)", flush=True)
        if a.aplicar:
            marcar_no_arquivo(ids, [v for v, _ in tem])
            if novos:
                baixar_ids(a.ytdlp, artista, [v for v, _ in novos], a.entrada, ids)
    if a.aplicar:
        print("\nPronto. Proximo passo: py mover_entrada.py  (previa)  e  py mover_entrada.py --aplicar")
    else:
        print("\nSe a previa estiver certa, rode de novo com --aplicar.")


if __name__ == "__main__":
    main()
