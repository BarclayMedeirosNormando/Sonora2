"""SIMULACAO da grade nova da radio (NAO altera nada na radio, nao copia arquivos).
Le o genero do catalogo (etapa1_nomes/saida/catalogo.db), le os programas dos scripts grade_*.py
e calcula, para cada programa: musicas disponiveis, tamanho da playlist (1 semana sem repetir) e variedade de artistas.
Gera: grade_simulacao.csv, grade_simulacao_escolhidas.json, grade_simulacao_resumo.txt
Uso: py grade_simulacao.py [--semente 1]
"""
import argparse, csv, json, math, random, re, sqlite3, unicodedata
from collections import defaultdict
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RADIO = Path(r"C:\ProjetosClaude\Radio\scripts")
if not RADIO.exists():
    RADIO = AQUI.parent / "Radio" / "scripts"
BANCO = AQUI / "etapa1_nomes" / "saida" / "catalogo.db"

# palavra-chave do programa -> generos do catalogo
MAPA = {
    "mpb": ["MPB"], "bossa": ["MPB", "Jazz"], "romantic": ["Românticas"], "acustic": ["MPB"],
    "balada": ["Românticas"], "soft": ["Românticas", "MPB"],
    "sertanejo": ["Sertanejo"], "viola": ["Sertanejo"], "sertao": ["Sertanejo"], "raiz": ["Sertanejo"],
    "forro": ["Forró"], "piseiro": ["Piseiro"],
    "pop": ["Pop"], "dance": ["Eletrônica", "Discoteca"], "axe": ["Axé"],
    "pagode": ["Pagode/Samba"], "samba": ["Pagode/Samba"],
    "r b": ["R&B/Soul"], "soul": ["R&B/Soul"], "k pop": ["K-Pop"], "kpop": ["K-Pop"],
    "gospel": ["Gospel"], "rock": ["Rock"], "metal": ["Rock"], "funk": ["Funk"], "rap": ["Rap"],
    "eletron": ["Eletrônica"], "disco": ["Discoteca"],
}
MANUAL = {"anos 80", "anos 90"}          # Quarta Retro / Flashbacks: o Barclay coloca as musicas a mao


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def ler_planos():
    planos = []
    for arq in ("grade_semana.py", "grade_sabado.py", "grade_domingo.py"):
        txt = (RADIO / arq).read_text(encoding="utf-8")
        ini = txt.index("SEG_SEX = [") if "SEG_SEX = [" in txt else txt.index("SAB = [") if "SAB = [" in txt else txt.index("DOM = [")
        fim = txt.index("out = []")
        ns = {}
        exec(txt[ini:fim], ns)
        planos += ns["PLANOS"]
    return planos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--semente", type=int, default=1)
    a = ap.parse_args()
    random.seed(a.semente)

    db = sqlite3.connect(BANCO)
    pool_geral = []
    for chave, nome, g, tags, titulo, arq, pasta in db.execute(
            "select a.chave, a.nome, coalesce(nullif(a.genero,''),'Outros'), coalesce(a.tags,''), f.titulo, f.arquivo, f.pasta "
            "from faixas f join artistas a on a.chave=f.artista_chave where f.principal=1"):
        pool_geral.append({"art": chave, "nome": nome, "g": g, "metal": "metal" in norm(tags), "tit": titulo or "", "arq": arq, "pasta": pasta or ""})
    print("Faixas principais no catalogo:", len(pool_geral))

    planos = ler_planos()
    linhas, escolhidas, resumo = [], {}, []
    gb_total = 0
    for nome, ini, dur, dias, chaves, excl in planos:
        por_dia = math.ceil(dur * 60 / 222)
        semana = por_dia * len(dias)
        atual = por_dia * 2 + 10
        alvo = max(atual, semana)
        if any(norm(c) in MANUAL for c in chaves):
            linhas.append([nome, ini, dur, len(dias), "MANUAL", "", "", alvo, "", "", "", "manual (voce coloca)"])
            continue
        ks = [norm(c) for c in chaves if not c.startswith("t:")]
        ts = [norm(c[2:]) for c in chaves if c.startswith("t:")]
        xs = [norm(c) for c in excl]
        gens = {g for k in ks for g in MAPA.get(k, [])}
        ex_g = {g for x in xs if x != "metal" or ts for g in MAPA.get(x, [])}   # "metal" so vira exclusao de genero nos programas por titulo
        metal_x = "metal" in xs
        quer_metal = "metal" in ks
        cand = []
        for m in pool_geral:
            if ts:                                           # programa por TITULO (Fim de Noite / Domingo Apaixonado)
                if m["g"] in ex_g or m["g"] == "Outros":
                    continue
                nt = " " + norm(m["tit"]) + " "
                if not any(" " + t + " " in nt for t in ts):
                    continue
            else:
                if m["g"] not in gens:
                    continue
                if metal_x and m["metal"]:
                    continue
                if quer_metal and not m["metal"]:
                    continue
                if m["g"] in ex_g:
                    continue
            cand.append(m)
        por_art = defaultdict(list)
        for m in cand:
            por_art[m["art"]].append(m)
        for v in por_art.values():
            random.shuffle(v)
        artistas = list(por_art)
        random.shuffle(artistas)
        esc, rodada = [], 0
        while len(esc) < alvo and artistas:                  # uma musica de cada artista por rodada = variedade
            nova = []
            for ar in artistas:
                if rodada < len(por_art[ar]):
                    esc.append(por_art[ar][rodada]); nova.append(ar)
                    if len(esc) >= alvo:
                        break
            artistas = nova; rodada += 1
        random.shuffle(esc)
        maxp = max((sum(1 for x in esc if x["art"] == ar) for ar in {x["art"] for x in esc}), default=0)
        dias_sem_rep = round(len(esc) / por_dia, 1) if por_dia else 0
        sem_rep_semanas = round(len(esc) / semana, 1) if semana else 0
        sit = "ok" if len(esc) >= alvo else f"POUCAS ({len(esc)} de {alvo})"
        linhas.append([nome, ini, dur, len(dias), "/".join(sorted(gens)) or "titulo", len(cand), len(por_art), alvo, len(esc),
                       len({x["art"] for x in esc}), maxp, f"{sem_rep_semanas} sem. sem repetir | {sit}"])
        escolhidas[nome] = [x["pasta"] + "\\" + x["arq"] for x in esc]

    todas = {x for v in escolhidas.values() for x in v}
    tam = {}
    for r in db.execute("select pasta, arquivo, tamanho from faixas where principal=1"):
        tam[(r[0] or "") + "\\" + r[1]] = r[2] or 0
    gb = sum(tam.get(x, 0) for x in todas) / 1e9
    with open(AQUI / "grade_simulacao.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["programa", "inicio", "min", "vezes_semana", "generos", "disponiveis", "artistas_disp", "alvo", "escolhidas", "artistas_usados", "max_por_artista", "situacao"])
        w.writerows(linhas)
    (AQUI / "grade_simulacao_escolhidas.json").write_text(json.dumps(escolhidas, ensure_ascii=False), encoding="utf-8")
    print(f"{'programa':26} {'min':>4} {'vz':>2} {'disp':>5} {'art':>4} {'alvo':>5} {'esc':>5} {'artUsados':>9} {'max/art':>7}  situacao")
    for l in linhas:
        print(f"{l[0][:26]:26} {l[2]:>4} {l[3]:>2} {str(l[5]):>5} {str(l[6]):>4} {l[7]:>5} {str(l[8]):>5} {str(l[9]):>9} {str(l[10]):>7}  {l[11]}")
    msg = f"\nMusicas DIFERENTES usadas na grade: {len(todas)}  (~{gb:.0f} GB)"
    print(msg)
    (AQUI / "grade_simulacao_resumo.txt").write_text(msg, encoding="utf-8")


if __name__ == "__main__":
    main()
