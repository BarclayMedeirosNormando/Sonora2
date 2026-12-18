"""Sugere generos para artistas usando as tags do Last.fm.  NAO altera nada sozinho.

Uso (na pasta Sonora2):
  py sugerir_generos_lastfm.py              -> artistas hoje em "Outros" (teste com --limite 20)
  py sugerir_generos_lastfm.py --todos      -> todos os artistas
  opcoes: --limite N   --genero "Outros"

A chave vem da variavel de ambiente LASTFM_CHAVE ou da linha  $LASTFM_CHAVE = "..."  do config_local.ps1.
Gera:
  sugestoes_generos_lastfm.csv   artista;faixas;genero_atual;sugerido;peso;tags
  correcoes_lastfm.txt           linhas "genero;Artista;Genero" so dos casos confiaveis (para voce revisar e colar no correcoes.csv)
Retoma sozinho: as respostas ficam em lastfm_cache.json.
"""
import argparse, collections, csv, json, os, re, sqlite3, sys, time, urllib.parse, urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI / "etapa1_nomes"))
from generos import mapear          # mesmas regras de tags -> genero do pipeline
from nomes import sem_acento

BANCO = AQUI / "etapa1_nomes" / "saida" / "catalogo.db"
CORRECOES = AQUI / "etapa1_nomes" / "correcoes.csv"
CACHE = AQUI / "lastfm_cache.json"
IGNORAR = re.compile(r"^(\d{4}s|\d{2}s|seen live|favou?rites?|male vocalists?|female vocalists?|brazil(ian)?|"
                     r"latin|singer-songwriter|american|british|spotify|all|under ?rated|love|music|"
                     r"mpb brasil|brasil|bra[sz]il)$")
CONFIAVEL_MIN_PESO = 60   # soma das contagens das tags que votaram no genero vencedor


def chave_api():
    k = os.environ.get("LASTFM_CHAVE", "").strip()
    if k:
        return k
    p = AQUI / "config_local.ps1"
    if p.exists():
        m = re.search(r"\$LASTFM_CHAVE\s*=\s*['\"]([^'\"]+)['\"]", p.read_text(encoding="utf-8-sig", errors="ignore"))
        if m:
            return m.group(1).strip()
    return ""


def top_tags(artista, chave):
    url = "https://ws.audioscrobbler.com/2.0/?" + urllib.parse.urlencode(
        {"method": "artist.gettoptags", "artist": artista, "autocorrect": 1, "api_key": chave, "format": "json"})
    req = urllib.request.Request(url, headers={"User-Agent": "Sonora/1.0 (uso pessoal)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read().decode("utf-8"))
    if "error" in d:
        return None, d.get("message", "erro")
    return [(t["name"], int(t.get("count", 0))) for t in d.get("toptags", {}).get("tag", [])][:15], ""


def decidir(tags, artista):
    votos = collections.Counter()
    nome = sem_acento(artista).casefold()
    for nome_tag, cont in tags:
        t = nome_tag.strip().casefold()
        if cont < 10 or IGNORAR.match(t) or sem_acento(t) == nome:
            continue
        g = mapear(t)
        if g:
            votos[g] += cont
    if not votos:
        return "", 0
    g, peso = votos.most_common(1)[0]
    return g, peso


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--todos", action="store_true")
    ap.add_argument("--genero", default="Outros")
    ap.add_argument("--limite", type=int, default=0)
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    chave = chave_api()
    if not chave:
        print('Chave nao encontrada. Coloque no config_local.ps1 a linha:  $LASTFM_CHAVE = "SUA_CHAVE"')
        return

    ja_corrigidos = set()
    if CORRECOES.exists():
        for lin in open(CORRECOES, encoding="utf-8-sig", errors="ignore"):
            p_ = lin.rstrip("\n").split(";")
            if len(p_) >= 3 and p_[0].strip().lower() == "genero":
                ja_corrigidos.add(sem_acento(p_[1]).casefold().strip())
    db = sqlite3.connect(BANCO)
    linhas = [{"artista": n, "faixas": str(f or 0), "genero": g or "Outros"}
              for n, f, g in db.execute("select nome, faixas, genero from artistas where faixas > 0")]
    alvo = [l for l in linhas if (a.todos or l["genero"] == a.genero)
            and sem_acento(l["artista"]).casefold().strip() not in ja_corrigidos]
    alvo.sort(key=lambda l: -int(l["faixas"] or 0))   # os maiores primeiro
    if a.limite:
        alvo = alvo[:a.limite]
    print(f"Artistas a consultar: {len(alvo)}")

    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    out, corr = [], []
    novos = 0
    for i, l in enumerate(alvo, 1):
        nome = l["artista"]
        if nome not in cache:
            try:
                tags, erro = top_tags(nome, chave)
            except Exception as e:
                tags, erro = None, str(e)
                if "403" in erro or "429" in erro:
                    print("Last.fm recusou (limite ou chave). Espere e rode de novo:", erro)
                    break
            cache[nome] = {"tags": tags, "erro": erro}
            novos += 1
            time.sleep(0.25)
            if novos % 50 == 0:
                CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
                print(f"  {i}/{len(alvo)}")
        c = cache[nome]
        tags = c["tags"] or []
        g, peso = decidir(tags, nome) if tags else ("", 0)
        out.append([nome, l["faixas"], l["genero"], g, peso, ", ".join(f"{t}({n})" for t, n in tags[:6])])
        if g and peso >= CONFIAVEL_MIN_PESO and g != l["genero"]:
            corr.append(f"genero;{nome};{g}")
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")

    with open(AQUI / "sugestoes_generos_lastfm.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["artista", "faixas", "genero_atual", "sugerido", "peso", "tags"])
        w.writerows(out)
    (AQUI / "correcoes_lastfm.txt").write_text("\n".join(corr) + "\n", encoding="utf-8")

    com = sum(1 for o in out if o[3])
    print(f"\nConsultados: {len(out)} | com sugestao: {com} | confiaveis (vao para correcoes_lastfm.txt): {len(corr)}")
    cont = collections.Counter(o[3] for o in out if o[3])
    for g, n in cont.most_common(10):
        print(f"  {g}: {n}")
    print("Revise sugestoes_generos_lastfm.csv e correcoes_lastfm.txt. Nada foi alterado no correcoes.csv.")


if __name__ == "__main__":
    main()
