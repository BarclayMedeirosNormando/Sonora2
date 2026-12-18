"""Define o genero (Forro / Piseiro) de artistas sem genero e acrescenta em etapa1_nomes\\correcoes.csv.

 1) Lista fixa (artistas conferidos pelo Barclay no painel).
 2) Opcional: todos os artistas importados do pack FORRO para a Biblioteca
    (pastas de G:\\Meu Drive\\Musicas\\Biblioteca com MP3 criados entre --de e --ate).

Nao mexe em artista que ja tem linha 'genero;' no correcoes.csv. Faz backup antes de gravar.
  py corrigir_generos_forro.py                         -> so mostra (lista fixa)
  py corrigir_generos_forro.py --pack                  -> so mostra (lista fixa + artistas do pack de hoje 12:00-15:00)
  py corrigir_generos_forro.py --pack --aplicar        -> grava
  opcoes: --de "2026-11-23 12:00" --ate "2026-11-23 15:00"
"""
import re, shutil, sys, unicodedata
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CORR = AQUI / "etapa1_nomes" / "correcoes.csv"
BIBLIOTECA = Path(r"G:\Meu Drive\Musicas\Biblioteca")

FORRO = ["Felipe Amorim", "Fulô de Mandacaru", "Aldair Soares", "Henry Freitas", "Jonas Esticado",
         "Iguinho e Lulinha", "Brisa Star", "Caninana", "Cavalo De Pau", "Kadu Martins",
         "Michele Andrade", "Batista Lima", "Coração Bandido"]
PISEIRO = ["Márcia Fellipe", "Raphaela Santos", "Renanzin Pressão"]


def chave(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def arg(nome, padrao):
    if nome in sys.argv:
        i = sys.argv.index(nome)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return padrao


def artistas_do_pack(de, ate):
    achados = {}
    if not BIBLIOTECA.exists():
        print("Biblioteca nao encontrada:", BIBLIOTECA)
        return achados
    for pasta in BIBLIOTECA.iterdir():
        if not pasta.is_dir():
            continue
        n = 0
        for f in pasta.glob("*.mp3"):
            try:
                t = datetime.fromtimestamp(f.stat().st_ctime)
            except OSError:
                continue
            if de <= t <= ate:
                n += 1
        if n:
            achados[pasta.name] = n
    return achados


def main(aplicar, pack):
    txt = CORR.read_bytes()
    crlf = b"\r\n" in txt
    texto = txt.decode("utf-8-sig", errors="replace")
    ja = {chave(l.split(";")[1]) for l in texto.splitlines()
          if l.lower().startswith("genero;") and len(l.split(";")) >= 3}
    pedidos = [(n, "Forró") for n in FORRO] + [(n, "Piseiro") for n in PISEIRO]
    if pack:
        de = datetime.strptime(arg("--de", "2026-11-23 12:00"), "%Y-%m-%d %H:%M")
        ate = datetime.strptime(arg("--ate", "2026-11-23 15:00"), "%Y-%m-%d %H:%M")
        ach = artistas_do_pack(de, ate)
        print(f"Artistas do pack (MP3 criados entre {de:%d/%m %H:%M} e {ate:%d/%m %H:%M}): {len(ach)}")
        fixos = {chave(n) for n, _ in pedidos}
        pedidos += [(n, "Forró") for n in sorted(ach) if chave(n) not in fixos]
    novas, puladas = [], 0
    for nome, g in pedidos:
        k = chave(nome)
        if k in ja:
            puladas += 1
            continue
        ja.add(k)
        novas.append(f"genero;{nome};{g}")
    print(f"Linhas novas: {len(novas)} | ja tinham genero (puladas): {puladas}")
    for l in novas[:40]:
        print("  ", l)
    if len(novas) > 40:
        print(f"   ... e mais {len(novas) - 40}")
    if not aplicar:
        print("\n(so mostrei. Para gravar, repita o comando com --aplicar)")
        return
    if not novas:
        return
    shutil.copy2(CORR, CORR.with_name("correcoes_antes_forro.csv.bak"))
    nl = "\r\n" if crlf else "\n"
    extra = ("" if texto.endswith(("\n", "\r")) else nl) + "# --- generos forro/piseiro (23/11) ---" + nl + nl.join(novas) + nl
    with open(CORR, "ab") as fh:
        fh.write(extra.encode("utf-8"))
    print("Gravado em", CORR)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    main("--aplicar" in sys.argv, "--pack" in sys.argv)
