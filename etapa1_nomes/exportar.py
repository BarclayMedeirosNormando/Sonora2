"""Exporta saida/catalogo.db para JSONs que o app Sonora 2.0 le.

    py exportar.py [--saida saida]

Gera saida/app/:
  indice.json           generos + artistas (leve, carrega na abertura do app)
  artistas/<slug>.json  faixas de cada artista (carrega ao abrir o artista)
  faixas_busca.json     indice compacto de todas as faixas [id, titulo, versao, artistaId] (busca por musica)
  sem_artista.json      faixas que o nome nao permitiu identificar (por pasta)
  catalogo.zip          tudo acima compactado (e o que se publica no painel)
As fotos NAO vao no catalogo: cada artista guarda o endereco (Deezer) e o app baixa a foto
na primeira vez que ela aparece, guardando no celular.
So entram faixas principais (repetidas ficam de fora).
"""
import argparse
import csv
import json
import re
import shutil
import sqlite3
import sys
import zipfile
from pathlib import Path

from nomes import chave, ler_linhas_csv

OUTROS = "Outros"


def ler_fotos_correcao(caminho):
    """correcoes.csv: linhas 'foto;Artista;https://...' trocam a foto do artista (vem do painel_artistas.html).
    Se a mesma linha aparecer mais de uma vez, vale a ultima. 'foto;Artista;-' remove a foto."""
    fotos = {}
    p = Path(caminho)
    if not p.exists():
        return fotos
    for linha in ler_linhas_csv(p):
        if len(linha) < 3 or linha[0].strip().lower() != "foto":
            continue
        fotos[chave(linha[1].strip())] = linha[2].strip()
    return fotos


def ler_titulos_correcao(caminho):
    """correcoes.csv: 'titulo;<id do arquivo no Drive>;Novo titulo' (vem do painel). A ultima linha de cada id vale."""
    t = {}
    p = Path(caminho)
    if p.exists():
        for linha in ler_linhas_csv(p):
            if len(linha) >= 3 and linha[0].strip().lower() == "titulo" and linha[2].strip():
                t[linha[1].strip()] = linha[2].strip()
    return t


def titulo_simples(t):
    """Titulo sem parenteses, "- Remastered" e "feat.", para comparar com o do Deezer."""
    t = re.sub(r"[\(\[].*?[\)\]]", " ", t or "")
    t = re.sub(r"\s-\s.*$|\b(feat|ft)\b.*$", " ", t, flags=re.I)
    return chave(t)


def mais_tocadas(titulos, lista, n=5):
    """ids das musicas da biblioteca que estao entre as mais populares do artista, em ordem.
    Havendo varias gravacoes, prefere a normal (sem "ao vivo", remix etc.)."""
    por_titulo = {}
    for item in lista:
        k = titulo_simples(item["titulo"])
        v = f"{item.get('versao') or ''} {item['titulo']}"
        outra = bool(re.search(r"\blive\b|ao vivo|demo|remix|mix\b|instrumental|karaoke|ac[uú]stic|acoustic|take", v, re.I))
        peso = (outra, bool(item.get("versao")), "(" in item["titulo"], len(item["titulo"]))
        if k and (k not in por_titulo or peso < por_titulo[k][0]):
            por_titulo[k] = (peso, item["id"])
    ids = []
    for t in titulos:
        achou = por_titulo.get(titulo_simples(t))
        if achou and achou[1] not in ids:
            ids.append(achou[1])
        if len(ids) == n:
            break
    return ids if len(ids) >= 3 else []      # com 1 ou 2 a secao nao faz sentido


def slug(k):
    return "".join(c if c.isalnum() else "_" for c in k)[:60]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", default="saida")
    ap.add_argument("--correcoes", default="correcoes.csv")
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    saida = Path(args.saida)
    db = sqlite3.connect(saida / "catalogo.db")
    db.row_factory = sqlite3.Row
    out = saida / "app"
    if out.exists():
        shutil.rmtree(out)
    (out / "artistas").mkdir(parents=True)
    urls = {}
    arq_art = saida / "artistas.json"
    if arq_art.exists():
        for k, v in json.loads(arq_art.read_text(encoding="utf-8")).items():
            if v.get("foto_url"):
                urls[k] = v["foto_url"]

    arq_pop = saida / "populares.json"                    # feito pelo buscar_populares.py (opcional)
    try:
        populares = json.loads(arq_pop.read_text(encoding="utf-8")) if arq_pop.exists() else {}
    except ValueError:
        populares = {}
    n_top = 0

    fotos_corr = ler_fotos_correcao(args.correcoes)
    titulos_corr = ler_titulos_correcao(args.correcoes)

    faixas = {}
    for f in db.execute("""select id, titulo, versao, convidados, artista_chave, pasta
                           from faixas where principal=1 order by lower(titulo)"""):
        faixas.setdefault(f["artista_chave"], []).append(f)

    artistas, generos, n_fotos = [], {}, 0
    n_sem_foto = 0
    pdir = saida / "painel"                               # so para o painel; nao vai no catalogo.zip nem no app
    if pdir.exists():
        shutil.rmtree(pdir)
    (pdir / "artistas").mkdir(parents=True)
    todos = []
    busca = []
    for a in db.execute("select * from artistas order by faixas desc"):
        fs = faixas.get(a["chave"])
        if not fs:
            continue
        g = a["genero"] or OUTROS
        foto = None
        if a["foto"] and urls.get(a["chave"]):
            foto, n_fotos = urls[a["chave"]], n_fotos + 1
        if a["chave"] in fotos_corr:                      # foto escolhida no painel_artistas.html
            url = fotos_corr[a["chave"]]
            foto = url if url.startswith("http") else None
            n_fotos += 1 if foto else 0
        s = slug(a["chave"])
        # o painel enxerga TODOS os artistas (inclusive sem foto), para dar para corrigir; o app so os com foto
        pj = {"id": s, "nome": a["nome"], "genero": g, "foto": foto, "faixas": [
            {k: v for k, v in (("id", f["id"]), ("titulo", titulos_corr.get(f["id"], f["titulo"])),
                               ("versao", f["versao"]), ("convidados", f["convidados"])) if v}
            for f in fs]}
        (pdir / "artistas" / f"{s}.json").write_text(json.dumps(pj, ensure_ascii=False), encoding="utf-8")
        todos.append({"id": s, "nome": a["nome"], "genero": g, "foto": foto, "faixas": len(fs)})
        if not foto:                                      # artista sem foto fica fora do app
            n_sem_foto += 1
            continue
        artistas.append({"id": s, "nome": a["nome"], "genero": g, "foto": foto, "faixas": len(fs)})
        generos.setdefault(g, {"nome": g, "artistas": 0, "faixas": 0})
        generos[g]["artistas"] += 1
        generos[g]["faixas"] += len(fs)
        lista = []
        for f in fs:
            titulo = titulos_corr.get(f["id"], f["titulo"])
            busca.append([f["id"], titulo, f["versao"] or "", s])
            item = {"id": f["id"], "titulo": titulo}
            if f["versao"]:
                item["versao"] = f["versao"]
            if f["convidados"]:
                item["convidados"] = f["convidados"]
            lista.append(item)
        pagina = {"id": s, "nome": a["nome"], "genero": g, "foto": foto, "faixas": lista}
        top = mais_tocadas(populares.get(a["chave"], []), lista)
        if top:
            pagina["top"] = top
            n_top += 1
        (out / "artistas" / f"{s}.json").write_text(
            json.dumps(pagina, ensure_ascii=False), encoding="utf-8")

    ordem = sorted(generos.values(), key=lambda x: (x["nome"] == OUTROS, -x["faixas"]))
    (out / "indice.json").write_text(json.dumps(
        {"generos": ordem, "artistas": artistas}, ensure_ascii=False), encoding="utf-8")

    (pdir / "indice.json").write_text(json.dumps(
        {"generos": ordem, "artistas": todos}, ensure_ascii=False), encoding="utf-8")

    (out / "faixas_busca.json").write_text(
        json.dumps(busca, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    sem = {}
    for f in db.execute("""select id, arquivo, pasta from faixas
                           where principal=1 and (artista_chave is null or artista_chave='')"""):
        sem.setdefault(f["pasta"] or "", []).append({"id": f["id"], "arquivo": f["arquivo"]})
    (out / "sem_artista.json").write_text(json.dumps(sem, ensure_ascii=False), encoding="utf-8")

    zpath = saida / "catalogo.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(out.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(out).as_posix())
    print(f"{len(artistas)} artistas, {len(generos)} generos, {n_fotos} fotos (por endereco)")
    print(f"{n_top} artistas com a secao Mais tocadas")
    print(f"{n_sem_foto} artistas sem foto ficaram fora do catalogo")
    print(f"Zip: {zpath} ({zpath.stat().st_size / 1e6:.1f} MB)")
    print(f"{sum(len(v) for v in sem.values())} faixas sem artista em {len(sem)} pastas")
    print(f"Pronto: {out}")


if __name__ == "__main__":
    main()
