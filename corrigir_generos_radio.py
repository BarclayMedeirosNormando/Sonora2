"""Forca o genero no app Sonora para os artistas da lista de download da radio.

Le  C:\\ProjetosClaude\\Radio\\artistas_para_baixar.txt  (Nome | Genero | n) e acrescenta linhas
'genero;Nome;Genero' em etapa1_nomes\\correcoes.csv (valem por cima do automatico).
- Nao mexe em artista que ja tem 'genero;' no correcoes.csv.
- 'Anos 80' e 'Anos 90' nao sao genero: ignorados (o app decide pelas tags).
- 'Pop' e 'Dance' so entram quando o MusicBrainz nao achou genero para o artista.
Faz backup do correcoes.csv antes. Rode:  py corrigir_generos_radio.py            (so mostra)
                                          py corrigir_generos_radio.py --aplicar  (grava)
"""
import json, shutil, sys, unicodedata, re
from pathlib import Path

AQUI = Path(__file__).resolve().parent
LISTA = Path(r"C:\ProjetosClaude\Radio\artistas_para_baixar.txt")
if not LISTA.exists():
    LISTA = AQUI.parent / "Radio" / "artistas_para_baixar.txt"
CORR = AQUI / "etapa1_nomes" / "correcoes.csv"
BANCO = AQUI / "etapa1_nomes" / "saida" / "artistas.json"
MAPA = {"Funk": "Funk", "Pagode": "Pagode/Samba", "Rap": "Rap", "Gospel": "Gospel", "MPB": "MPB",
        "Axe": "Axé", "Axé": "Axé", "Forró": "Forró", "Forro": "Forró", "Sertanejo": "Sertanejo",
        "Reggae": "Reggae", "K-Pop": "K-Pop", "Rock": "Rock", "Metal": "Rock",
        "Pop": "Pop", "Dance": "Eletrônica"}
GENERICOS = {"Pop", "Dance"}


def chave(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def main(aplicar):
    txt = CORR.read_bytes()
    crlf = b"\r\n" in txt
    texto = txt.decode("utf-8-sig", errors="replace")
    ja = {chave(l.split(";")[1]) for l in texto.splitlines()
          if l.lower().startswith("genero;") and len(l.split(";")) >= 3}
    banco = json.loads(BANCO.read_text(encoding="utf-8")) if BANCO.exists() else {}
    novas, puladas = [], {"ja_tem": 0, "anos": 0, "generico_com_tag": 0}
    for linha in LISTA.read_text(encoding="utf-8-sig").splitlines():
        if not linha.strip() or linha.startswith("#"):
            continue
        p = [x.strip() for x in linha.split("|")]
        if len(p) < 2:
            continue
        nome, g = p[0], p[1]
        if g not in MAPA:
            puladas["anos"] += 1
            continue
        k = chave(nome)
        if k in ja:
            puladas["ja_tem"] += 1
            continue
        if g in GENERICOS and banco.get(k, {}).get("mb_tags"):
            puladas["generico_com_tag"] += 1
            continue
        ja.add(k)
        novas.append(f"genero;{nome};{MAPA[g]}")
    print(f"Linhas novas: {len(novas)} | puladas: {puladas}")
    for l in novas[:15]:
        print("  ", l)
    if not aplicar:
        print("\n(so mostrei. Para gravar: py corrigir_generos_radio.py --aplicar)")
        return
    shutil.copy2(CORR, CORR.with_name("correcoes_antes_radio.csv.bak"))
    nl = "\r\n" if crlf else "\n"
    extra = ("" if texto.endswith(("\n", "\r")) else nl) + "# --- generos da lista de download da radio ---" + nl + nl.join(novas) + nl
    with open(CORR, "ab") as fh:
        fh.write(extra.encode("utf-8"))
    print("Gravado em", CORR)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    main("--aplicar" in sys.argv)
