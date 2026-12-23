#!/usr/bin/env python3
"""Painel local para corrigir ARTISTA e TITULO das musicas da biblioteca, vendo e aplicando pelo navegador.

Uso:  py painel_corrigir.py          (ou duplo clique em abrir_corrigir.bat)
      py painel_corrigir.py --biblioteca "G:\\outra\\pasta"
So aceita conexoes deste computador (127.0.0.1). Ctrl+C para fechar.

O que ele sugere (le so os NOMES dos arquivos; nao abre nenhum MP3):
  - "Artista - Artista - Titulo.mp3"          -> tira o artista repetido      (confianca ALTA)
  - "Pasta - Outro Artista - Titulo.mp3"      -> a pasta e nome de musica/album/gravadora; o artista de verdade
                                                 esta no nome. ALTA se esse artista ja existe na biblioteca, MEDIA se nao.
Voce confere, edita artista/titulo se quiser, marca e clica em Aplicar: o arquivo e renomeado e movido para
<biblioteca>\\<Artista>\\<Artista> - <Titulo>.mp3. Nada e apagado. Cada aplicacao e um "lote" que da para desfazer.
Depois: .\\atualizar_musicas.ps1  e  .\\publicar_web.ps1  para o app refletir (ou use a aba "Atualizar o app" do painel).

Abas do painel:
  - Correcoes:  as sugestoes acima; o campo Artista sugere as pastas que ja existem (evita criar pasta duplicada).
  - Duplicadas: quando o arquivo certo JA existe, mostra os dois lado a lado (com o tamanho) e voce escolhe qual manter.
                O outro vai para <pasta Musicas>\\_Duplicadas (nada e apagado; da para desfazer pelo lote).
  - Atualizar o app: botoes que rodam atualizar_musicas.ps1, publicar_web.ps1 e gerar_apk.ps1 -Publicar, com o log ao vivo.
"""
import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.request
import webbrowser
import mimetypes
from difflib import SequenceMatcher
from collections import Counter, defaultdict
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

RAIZ = Path(__file__).resolve().parent
PAGINA = RAIZ / "painel_corrigir.html"
LOG = RAIZ / "corrigir_artistas_log.csv"
IGNORADOS = RAIZ / "corrigir_ignorados.json"
PADRAO = Path(r"G:\Meu Drive\Musicas\Entrada_Organizada")
EXT = {".mp3", ".m4a", ".flac", ".wav", ".ogg", ".opus", ".aac"}
ILEGAIS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
ENFEITE = re.compile(r"^(ao vivo|oficial|official|clipe|video|v[ií]deo|version \d+|dvd\b.*|cd\b.*|live)$", re.I)

POWERSHELL = os.environ.get("PAINEL_POWERSHELL", "powershell")
# Unicos comandos que o painel sabe rodar (lista fixa: nada vem do navegador alem da escolha do nome).
PASSO_LIMITE_S = int(os.environ.get("PAINEL_PASSO_LIMITE", 3 * 60 * 60))   # um passo que passar disso e encerrado
BATIMENTO_S = int(os.environ.get("PAINEL_BATIMENTO", 60))             # "ainda rodando" a cada tanto
TAREFAS = {
    "atualizar": ("Atualizar o catalogo", [["atualizar_musicas.ps1"]]),
    "web": ("Publicar web e iPhone", [["publicar_web.ps1"]]),
    "apk": ("Gerar e publicar o APK", [["gerar_apk.ps1", "-Publicar"]]),
    "tudo": ("Atualizar o catalogo e publicar a web", [["atualizar_musicas.ps1"], ["publicar_web.ps1"]]),
    # passos .py rodam com o mesmo Python do painel
    "imp_previa": ("Previa do download (nada e baixado)", [["baixar_artistas.py", "--arquivo", "@ARQUIVO"]]),
    "imp_baixar": ("Baixar as musicas", [["baixar_artistas.py", "--arquivo", "@ARQUIVO", "--aplicar"]]),
    "imp_entrada_previa": ("Previa: organizar a pasta Entrada", [["mover_entrada.py"]]),
    "imp_entrada": ("Organizar a pasta Entrada", [["mover_entrada.py", "--aplicar"]]),
    "imp_tudo": ("Baixar, organizar e atualizar o catalogo",
                 [["baixar_artistas.py", "--arquivo", "@ARQUIVO", "--aplicar"], ["mover_entrada.py", "--aplicar"],
                  ["atualizar_musicas.ps1"]]),
    "auditar": ("Reauditar a biblioteca (curtas e vazias)", [["auditar_biblioteca.py"]]),
}
ARQUIVO_ARTISTAS = Path(os.environ.get("PAINEL_ARTISTAS") or (Path(os.path.expanduser("~")) / "Desktop" / "artistas.txt"))
HISTORICO = RAIZ / "painel_historico.json"
CORRECOES = RAIZ / "etapa1_nomes" / "correcoes.csv"
INDICE = RAIZ / "app" / "assets" / "catalogo" / "indice.json"
CONFIG_LOCAL = RAIZ / "config_local.ps1"
BACKEND = "https://sonora-backend-99445390129.us-central1.run.app"

estado = {"biblioteca": PADRAO, "analisando": False, "feitos": 0, "total": 0, "sugestoes": [], "duplicadas": [],
          "artistas": [], "conhecidos": {}, "existentes": {}, "contagem": {}, "curtas": [], "unir": [], "erro": None}
tarefa = {"rodando": False, "nome": "", "linhas": [], "codigo": None, "proc": None, "parar": False}
trava = threading.Lock()


def norm(txt):
    txt = unicodedata.normalize("NFKD", txt)
    txt = "".join(c for c in txt if not unicodedata.combining(c)).casefold()
    txt = re.sub(r"^the\s+", "", txt).replace("&", " e ")
    return re.sub(r"[^a-z0-9]+", "", txt)


def limpar(txt):
    txt = ILEGAIS.sub("", txt or "")
    return re.sub(r"\s+", " ", txt).strip(" .-")


def chave_rel(rel):
    return unicodedata.normalize("NFC", rel).casefold()


def tamanho(caminho):
    try:
        return caminho.stat().st_size
    except OSError:
        return None


def ignorados():
    try:
        return set(json.loads(IGNORADOS.read_text(encoding="utf-8")))
    except Exception:
        return set()


def analisar():
    """Varre a biblioteca e monta as sugestoes (roda em segundo plano)."""
    bib = estado["biblioteca"]
    try:
        arquivos = []  # (pasta, rel, stem, ext)
        pastas = sorted(p for p in bib.iterdir() if p.is_dir() and not p.name.startswith("_"))
        estado["total"] = len(pastas)
        contagem = Counter()
        for i, pasta in enumerate(pastas, 1):
            for dirpath, _, nomes in os.walk(pasta):
                for nome in nomes:
                    stem, ext = os.path.splitext(nome)
                    if ext.lower() in EXT:
                        rel = str((Path(dirpath) / nome).relative_to(bib)).replace("\\", "/")
                        arquivos.append((pasta.name, rel, stem, ext))
                        contagem[pasta.name] += 1
            estado["feitos"] = i
        conhecidos = {}   # norm -> pasta (so artistas com 3+ musicas; usado para classificar)
        existentes = {}   # norm -> pasta (qualquer pasta com musica; evita criar pasta duplicada)
        for nome, n in contagem.most_common():
            existentes.setdefault(norm(nome), nome)
            if n >= 3:
                conhecidos.setdefault(norm(nome), nome)
        presentes = {chave_rel(rel) for _, rel, _, _ in arquivos}
        ign = ignorados()
        sug, dups = [], []

        def novo(pasta, rel, ext, artista, titulo, conf, motivo):
            item = dict(id=rel, pasta=pasta, arquivo=os.path.basename(rel), artista=artista,
                        titulo=titulo, conf=conf, motivo=motivo)
            pdest = existentes.get(norm(artista), artista)
            dest = f"{pdest}/{pdest} - {limpar(titulo)}{ext}"
            if chave_rel(dest) in presentes and chave_rel(dest) != chave_rel(rel):
                item["destino"] = dest      # o arquivo certo ja existe: vai para a aba Duplicadas
                item["tam_origem"] = tamanho(bib / rel)
                item["tam_destino"] = tamanho(bib / dest)
                dups.append(item)
            else:
                sug.append(item)

        for pasta, rel, stem, ext in arquivos:
            if rel in ign:
                continue
            partes = [p.strip() for p in stem.split(" - ") if p.strip()]
            # sem artista no nome: "Titulo.mp3", "01 - Titulo.mp3", "03 Titulo.mp3"
            sem = None
            if len(partes) == 1:
                sem = re.sub(r"^\d{1,3}[\s._-]+", "", partes[0]).strip()
            elif len(partes) == 2 and re.fullmatch(r"\d{1,3}", partes[0]):
                sem = partes[1]
            if sem:
                novo(pasta, rel, ext, pasta, sem, "sem", "sem artista no nome do arquivo")
                continue
            if partes and re.fullmatch(r"\d{1,3}", partes[0]) and len(partes) > 2:
                partes = partes[1:]
            if len(partes) < 3:
                # "Artista, Artista - Titulo" (artista repetido separado por virgula)
                if len(partes) == 2 and "," in partes[0]:
                    toks = [t.strip() for t in partes[0].split(",")]
                    if len(toks) > 1 and all(norm(t) == norm(pasta) for t in toks):
                        novo(pasta, rel, ext, pasta, partes[1], "alta", "artista repetido")
                continue
            kp = norm(pasta)
            if norm(partes[0]) != kp:
                continue                     # o 1o pedaco nao e a pasta: nao e o caso que tratamos aqui
            resto = partes[1:]
            while len(resto) > 1 and ENFEITE.match(resto[0]):
                resto = resto[1:]            # tira "Ao Vivo -", "Oficial -"...
            cand = resto[0]
            titulo = " - ".join(resto[1:]).strip()
            if not titulo:
                continue
            if norm(cand) == kp:
                novo(pasta, rel, ext, pasta, titulo, "alta", "artista repetido")
            elif norm(cand) in conhecidos:
                novo(pasta, rel, ext, conhecidos[norm(cand)], titulo, "alta", "artista ja existe na biblioteca")
            elif contagem[pasta] <= 3:
                novo(pasta, rel, ext, cand, titulo, "media", f"pasta '{pasta}' parece nome de musica/album")
        ordem = {"alta": 0, "media": 1, "sem": 2}
        sug.sort(key=lambda s: (ordem.get(s["conf"], 3), s["pasta"].casefold(), s["arquivo"].casefold()))
        dups.sort(key=lambda s: (s["pasta"].casefold(), s["arquivo"].casefold()))
        with trava:
            estado["sugestoes"] = sug
            estado["duplicadas"] = dups
            estado["conhecidos"] = conhecidos
            estado["existentes"] = existentes
            estado["contagem"] = dict(contagem)
            estado["curtas"] = [c for c in ler_curtas(bib) if c["id"] not in ign]
            estado["unir"] = [u for u in achar_similares(contagem) if u["id"] not in ign]
            estado["artistas"] = sorted(existentes.values(), key=str.casefold)
        estado["erro"] = None
    except Exception as e:  # noqa: BLE001
        estado["erro"] = str(e)
    finally:
        estado["analisando"] = False


def iniciar_analise():
    if estado["analisando"]:
        return
    estado.update(analisando=True, feitos=0, total=0, erro=None)
    threading.Thread(target=analisar, daemon=True).start()


def livre(destino):
    if not destino.exists():
        return destino
    for n in range(2, 1000):
        alt = destino.with_name(f"{destino.stem} ({n}){destino.suffix}")
        if not alt.exists():
            return alt
    raise RuntimeError("sem nome livre")


def aplicar(itens):
    bib = estado["biblioteca"].resolve()
    existentes = estado.get("existentes", {})
    lote = datetime.now().strftime("%Y%m%d_%H%M%S")
    ok, falhas = 0, []
    novo = not LOG.exists()
    with open(LOG, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        if novo:
            w.writerow(["lote", "quando", "origem", "destino"])
        for it in itens:
            rel = it.get("id", "")
            try:
                origem = (bib / rel).resolve()
                if bib not in origem.parents or not origem.is_file():
                    raise ValueError("arquivo nao encontrado")
                artista, titulo = limpar(it.get("artista")), limpar(it.get("titulo"))
                if not artista or not titulo:
                    raise ValueError("artista ou titulo vazio")
                pasta = existentes.get(norm(artista)) or artista
                destino = bib / pasta / f"{pasta} - {titulo}{origem.suffix}"
                if destino.resolve() == origem:
                    raise ValueError("ja esta certo")
                if destino.exists():
                    raise ValueError("ja existe um arquivo com esse nome")
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(origem), str(destino))
                w.writerow([lote, datetime.now().isoformat(timespec="seconds"), str(origem), str(destino)])
                existentes.setdefault(norm(pasta), pasta)
                ok += 1
            except Exception as e:  # noqa: BLE001
                falhas.append({"id": rel, "erro": str(e)})
    # tira da lista o que foi aplicado
    feitos = {it["id"] for it in itens} - {f["id"] for f in falhas}
    with trava:
        estado["sugestoes"] = [s for s in estado["sugestoes"] if s["id"] not in feitos]
    return {"lote": lote if ok else None, "aplicados": ok, "falhas": falhas}


def resolver_duplicadas(itens):
    """Para cada duplicada: manter='destino' (o arquivo de nome certo, que ja existe) move o de nome errado para
    <Musicas>\\_Duplicadas; manter='origem' move o que ja existe para _Duplicadas e da o nome certo ao outro."""
    bib = estado["biblioteca"].resolve()
    reserva = bib.parent / "_Duplicadas"
    por_id = {d["id"]: d for d in estado["duplicadas"]}
    lote = datetime.now().strftime("%Y%m%d_%H%M%S")
    ok, falhas, feitos, linhas = 0, [], set(), []

    def mover(a, b):
        b.parent.mkdir(parents=True, exist_ok=True)
        b = livre(b)
        shutil.move(str(a), str(b))
        return b

    for it in itens:
        rel = it.get("id", "")
        try:
            d = por_id.get(rel)
            if not d:
                raise ValueError("duplicada nao encontrada (analise de novo)")
            origem, destino = (bib / rel).resolve(), (bib / d["destino"]).resolve()
            for p in (origem, destino):
                if bib not in p.parents or not p.is_file():
                    raise ValueError("arquivo nao encontrado")
            manter = it.get("manter")
            quando = datetime.now().isoformat(timespec="seconds")
            if manter == "destino":
                novo = mover(origem, reserva / rel)
                pares = [(origem, novo)]
            elif manter == "origem":
                guardado = mover(destino, reserva / d["destino"])
                try:
                    mover(origem, destino)
                except Exception:
                    shutil.move(str(guardado), str(destino))   # desfaz o 1o passo
                    raise
                pares = [(destino, guardado), (origem, destino)]
            else:
                raise ValueError("escolha qual manter")
            linhas += [[lote, quando, str(a), str(b)] for a, b in pares]
            ok += 1
            feitos.add(rel)
        except Exception as e:  # noqa: BLE001
            falhas.append({"id": rel, "erro": str(e)})
    if linhas:
        novo_log = not LOG.exists()
        with open(LOG, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            if novo_log:
                w.writerow(["lote", "quando", "origem", "destino"])
            w.writerows(linhas)
    with trava:
        estado["duplicadas"] = [d for d in estado["duplicadas"] if d["id"] not in feitos]
    return {"lote": lote if ok else None, "resolvidas": ok, "falhas": falhas}



# ---------------------------------------------------------------- curtas e vazias
def ler_curtas(bib):
    """Le auditoria/musicas_curtas.csv e mantem so o que ainda existe na biblioteca."""
    csvp = RAIZ / "auditoria" / "musicas_curtas.csv"
    if not csvp.is_file():
        return []
    itens = []
    try:
        with open(csvp, newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f, delimiter=";"):
                rel = (r.get("arquivo") or "").replace("\\", "/")
                if not rel:
                    continue
                tam = tamanho(bib / rel)
                if tam is None:
                    continue
                try:
                    seg = int(float(r.get("segundos") or 0))
                except ValueError:
                    seg = 0
                itens.append(dict(id=rel, pasta=r.get("pasta_artista") or rel.split("/")[0], arquivo=os.path.basename(rel),
                                  segundos=seg, tam=tam, estimada=(r.get("duracao") == "estimada"),
                                  tipo="vazio" if tam < 10 * 1024 else "curta"))
    except Exception:  # noqa: BLE001
        return []
    itens.sort(key=lambda c: (c["tipo"] != "vazio", c["pasta"].casefold(), c["arquivo"].casefold()))
    return itens


def mover_curtas(itens):
    bib = estado["biblioteca"].resolve()
    por_id = {c["id"]: c for c in estado["curtas"]}
    lote = datetime.now().strftime("%Y%m%d_%H%M%S")
    ok, falhas, feitos, linhas = 0, [], set(), []
    for it in itens:
        rel = it.get("id", "")
        try:
            c = por_id.get(rel)
            if not c:
                raise ValueError("nao esta na lista (analise de novo)")
            origem = (bib / rel).resolve()
            if bib not in origem.parents or not origem.is_file():
                raise ValueError("arquivo nao encontrado")
            tipo = "_Vazios" if c["tipo"] == "vazio" else "_Curtas"
            destino = livre(bib.parent / tipo / c["pasta"] / origem.name)
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(origem), str(destino))
            linhas.append([lote, datetime.now().isoformat(timespec="seconds"), str(origem), str(destino)])
            ok += 1
            feitos.add(rel)
        except Exception as e:  # noqa: BLE001
            falhas.append({"id": rel, "erro": str(e)})
    gravar_log(linhas)
    with trava:
        estado["curtas"] = [c for c in estado["curtas"] if c["id"] not in feitos]
    return {"lote": lote if ok else None, "movidas": ok, "falhas": falhas}


def gravar_log(linhas):
    if not linhas:
        return
    novo_log = not LOG.exists()
    with open(LOG, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        if novo_log:
            w.writerow(["lote", "quando", "origem", "destino"])
        w.writerows(linhas)


# ---------------------------------------------------------------- unir artistas
PREFIXOS = ("banda", "grupo", "trio", "dupla", "conjunto", "os", "as", "o", "a")


def chave_fuzzy(nome):
    k = norm(nome)
    for pre in PREFIXOS:
        if k.startswith(pre) and len(k) - len(pre) >= 4:
            k = k[len(pre):]
            break
    return k.replace("ph", "f").replace("y", "i").replace("k", "c").replace("w", "v").replace("ll", "l").replace("ss", "s")


def unidos_existentes():
    """Nomes (normalizados) que ja aparecem em linhas 'unir;' do correcoes.csv."""
    nomes = set()
    try:
        for linha in CORRECOES.read_text(encoding="utf-8-sig").splitlines():
            partes = linha.split(";")
            if len(partes) >= 3 and partes[0].strip().lower() == "unir":
                nomes.add(norm(partes[1]))
                nomes.add(norm(partes[2]))
    except OSError:
        pass
    return nomes


def achar_similares(contagem):
    ja = unidos_existentes()
    nomes = [n for n in contagem if contagem[n] > 0]
    chaves = {n: chave_fuzzy(n) for n in nomes}
    baldes = defaultdict(list)
    for n in nomes:
        k = chaves[n]
        if len(k) >= 3:
            baldes[k[:3]].append(n)
            if len(k) >= 5:
                baldes["~" + k[-3:]].append(n)   # pega prefixos diferentes ("Banda X" x "X" ja e tratado em chave)
    vistos, saida = set(), []
    for lista in baldes.values():
        for i, a in enumerate(lista):
            for b in lista[i + 1:]:
                par = tuple(sorted((a, b), key=str.casefold))
                if par in vistos:
                    continue
                vistos.add(par)
                ka, kb = chaves[a], chaves[b]
                if norm(a) in ja and norm(b) in ja:
                    continue
                if re.sub(r"\D", "", ka) != re.sub(r"\D", "", kb):
                    continue
                if ka == kb:
                    ratio, motivo = 1.0, "mesmo nome (ignorando acento, prefixo e grafia)"
                else:
                    if min(len(ka), len(kb)) < 6:
                        continue
                    ratio = SequenceMatcher(None, ka, kb).ratio()
                    if ratio < 0.88:
                        continue
                    motivo = f"nomes muito parecidos ({int(ratio * 100)}%)"
                maior, menor = (a, b) if contagem[a] >= contagem[b] else (b, a)
                saida.append(dict(id=f"unir:{par[0]}||{par[1]}", a=maior, na=contagem[maior], b=menor, nb=contagem[menor],
                                  ratio=round(ratio, 3), motivo=motivo))
    saida.sort(key=lambda u: (-u["ratio"], -(u["na"] + u["nb"])))
    return saida


def aplicar_unir(itens):
    """itens: [{id, variante, display}] -> acrescenta 'unir;variante;display;' no correcoes.csv (mesmo fim de linha)."""
    if not CORRECOES.is_file():
        return {"erro": f"nao achei {CORRECOES}"}
    bruto = CORRECOES.read_bytes()
    eol = "\r\n" if b"\r\n" in bruto else "\n"
    texto = bruto.decode("utf-8")
    novas, feitos, falhas = [], set(), []
    for it in itens:
        v, d = limpar(it.get("variante")).replace(";", ""), limpar(it.get("display")).replace(";", "")
        if not v or not d or norm(v) == norm(d):
            falhas.append({"id": it.get("id"), "erro": "nomes invalidos"})
            continue
        novas.append(f"unir;{v};{d};")
        feitos.add(it.get("id"))
    if novas:
        if not texto.endswith(("\n", "\r")):
            texto += eol
        texto += f"# unidos pelo painel em {datetime.now():%Y-%m-%d %H:%M};;;" + eol + eol.join(novas) + eol
        shutil.copy2(CORRECOES, CORRECOES.with_name("correcoes.csv.bak"))
        CORRECOES.write_bytes(texto.encode("utf-8"))
    with trava:
        estado["unir"] = [u for u in estado["unir"] if u["id"] not in feitos]
    return {"unidos": len(novas), "falhas": falhas}


# ---------------------------------------------------------------- importar (artistas.txt)
def ler_artistas_txt():
    try:
        texto = ARQUIVO_ARTISTAS.read_text(encoding="utf-8-sig")
        existe = True
    except OSError:
        texto, existe = "", False
    baixados = 0
    try:
        baixados = sum(1 for l in (RAIZ / "baixados_ids.txt").read_text(encoding="utf-8", errors="replace").splitlines() if l.strip())
    except OSError:
        pass
    return {"caminho": str(ARQUIVO_ARTISTAS), "existe": existe, "texto": texto, "baixados": baixados}


def salvar_artistas_txt(texto):
    if not isinstance(texto, str) or len(texto) > 500_000:
        return {"erro": "texto invalido"}
    if ARQUIVO_ARTISTAS.exists():
        shutil.copy2(ARQUIVO_ARTISTAS, ARQUIVO_ARTISTAS.with_name(ARQUIVO_ARTISTAS.name + ".bak"))
    ARQUIVO_ARTISTAS.parent.mkdir(parents=True, exist_ok=True)
    ARQUIVO_ARTISTAS.write_text(texto.replace("\r\n", "\n"), encoding="utf-8", newline="\r\n" if os.name == "nt" else "\n")
    return {"ok": True}


# ---------------------------------------------------------------- visao geral e custo
def ler_historico():
    try:
        return json.loads(HISTORICO.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def gravar_historico(chave, nome, codigo, parou):
    h = ler_historico()
    h[chave] = {"nome": nome, "quando": datetime.now().isoformat(timespec="seconds"), "codigo": codigo, "parou": bool(parou)}
    try:
        HISTORICO.write_text(json.dumps(h, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def visao_geral():
    out = {"catalogo": None, "historico": ler_historico(),
           "pendentes": {"correcoes": len(estado["sugestoes"]), "duplicadas": len(estado["duplicadas"]),
                         "curtas": len(estado["curtas"]), "unir": len(estado["unir"])},
           "analisando": estado["analisando"], "lotes": len(lotes())}
    try:
        d = json.loads(INDICE.read_text(encoding="utf-8"))
        arts = d.get("artistas", [])
        out["catalogo"] = {
            "artistas": len(arts), "faixas": sum(a.get("faixas", 0) for a in arts),
            "sem_foto": sum(1 for a in arts if not a.get("foto")),
            "sem_genero": sum(1 for a in arts if not a.get("genero")),
            "generos": sorted(d.get("generos", []), key=lambda g: -g.get("faixas", 0))[:12],
            "top": [{"nome": a["nome"], "faixas": a.get("faixas", 0)} for a in sorted(arts, key=lambda a: -a.get("faixas", 0))[:10]],
            "atualizado": datetime.fromtimestamp(INDICE.stat().st_mtime).isoformat(timespec="minutes"),
        }
    except Exception as e:  # noqa: BLE001
        out["erro_catalogo"] = str(e)
    return out


def chave_painel_servidor():
    try:
        m = re.search(r"\$ChavePainelServidor\s*=\s*['\"]([^'\"]+)['\"]", CONFIG_LOCAL.read_text(encoding="utf-8-sig"))
        return m.group(1) if m else None
    except OSError:
        return None


def _get_backend(caminho, chave):
    req = urllib.request.Request(BACKEND + caminho, headers={"X-Painel-Chave": chave})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8"))


def uso_custo(dias):
    chave = chave_painel_servidor()
    if not chave:
        return {"erro": "nao achei $ChavePainelServidor no config_local.ps1"}
    out = {}
    try:
        resumo = _get_backend("/api/resumo", chave)
        out["cache"] = resumo.get("cacheMidia")
    except Exception as e:  # noqa: BLE001
        out["erro_resumo"] = "falha ao ler /api/resumo: " + str(e).replace(chave, "***")
    try:
        e = _get_backend(f"/api/admin/engajamento-contas?dias={int(dias)}", chave)
        out["engajamento"] = {k: e.get(k) for k in ("dias", "totalPlays", "ativasHoje", "ativas7d", "playsPorDia")}
    except Exception as ex:  # noqa: BLE001
        out["erro_engajamento"] = "falha ao ler engajamento: " + str(ex).replace(chave, "***")
    return out


# ---------------------------------------------------------------- ouvir (audio com Range)
def servir_audio(h, rel):
    bib = estado["biblioteca"].resolve()
    try:
        arq = (bib / rel).resolve()
        if bib not in arq.parents or not arq.is_file() or arq.suffix.lower() not in EXT:
            return h._json({"erro": "arquivo nao encontrado"}, 404)
        tam = arq.stat().st_size
    except Exception:  # noqa: BLE001
        return h._json({"erro": "arquivo nao encontrado"}, 404)
    ini, fim, codigo = 0, tam - 1, 200
    rng = h.headers.get("Range")
    if rng:
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng.strip())
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                ini = int(m.group(1))
                fim = min(int(m.group(2)), tam - 1) if m.group(2) else tam - 1
            else:
                ini = max(0, tam - int(m.group(2)))
            if ini > fim or ini >= tam:
                h.send_response(416)
                h.send_header("Content-Range", f"bytes */{tam}")
                h.end_headers()
                return
            codigo = 206
    tipo = mimetypes.guess_type(arq.name)[0] or "audio/mpeg"
    h.send_response(codigo)
    h.send_header("Content-Type", tipo)
    h.send_header("Accept-Ranges", "bytes")
    h.send_header("Content-Length", str(fim - ini + 1))
    if codigo == 206:
        h.send_header("Content-Range", f"bytes {ini}-{fim}/{tam}")
    h.send_header("Cache-Control", "no-store")
    h.end_headers()
    try:
        with open(arq, "rb") as f:
            f.seek(ini)
            resta = fim - ini + 1
            while resta > 0:
                bloco = f.read(min(65536, resta))
                if not bloco:
                    break
                h.wfile.write(bloco)
                resta -= len(bloco)
    except (ConnectionError, OSError):
        pass


def _codec_saida():
    if os.name == "nt":
        try:
            import ctypes
            return "cp%d" % ctypes.windll.kernel32.GetOEMCP()
        except Exception:  # noqa: BLE001
            return "cp850"
    return "utf-8"


def _linha(txt):
    tarefa["linhas"].append(txt)


def _rodar(chave):
    nome, passos = TAREFAS[chave]
    codigo = 0
    try:
        codec = _codec_saida()
        for passo in passos:
            script = RAIZ / passo[0]
            if not script.is_file():
                raise FileNotFoundError(f"nao achei {script.name} em {RAIZ}")
            args = [str(ARQUIVO_ARTISTAS) if a == "@ARQUIVO" else a for a in passo[1:]]
            _linha(f">>> {' '.join([passo[0], *args])}")
            amb = dict(os.environ)
            if script.suffix.lower() == ".py":
                cmd = [sys.executable, "-u", str(script), *args]
                amb.update(PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONUNBUFFERED="1")
                codec_passo = "utf-8"
            else:
                cmd = [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), *args]
                codec_passo = codec
            p = subprocess.Popen(cmd, cwd=str(RAIZ), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, env=amb)
            tarefa["proc"] = p
            inicio, ultimo = time.time(), [time.time()]

            def vigia(p=p, inicio=inicio, ultimo=ultimo):
                while p.poll() is None:
                    time.sleep(1)
                    agora = time.time()
                    if agora - inicio > PASSO_LIMITE_S and p.poll() is None:
                        _linha(f"--- passou de {PASSO_LIMITE_S // 60} min; encerrando este passo ---")
                        tarefa["limite"] = True
                        parar_tarefa()
                        return
                    if agora - ultimo[0] >= BATIMENTO_S:
                        ultimo[0] = agora
                        _linha(f"... ainda rodando ha {int((agora - inicio) // 60)} min (sem novas mensagens do script)")
            threading.Thread(target=vigia, daemon=True).start()
            for bruto in iter(p.stdout.readline, b""):
                ultimo[0] = time.time()
                txt = bruto.decode(codec_passo, "replace").rstrip("\r\n").split("\r")[-1]
                if txt.strip():
                    _linha(txt)
            codigo = p.wait()
            if codigo != 0:
                break
        if tarefa.get("limite"):
            _linha("--- terminou COM ERRO: o passo passou do tempo limite e foi encerrado ---")
        elif tarefa["parar"]:
            _linha("--- interrompido por voce ---")
        elif codigo == 0:
            _linha(f"--- {nome}: terminou sem erro ---")
        else:
            _linha(f"--- {nome}: terminou COM ERRO (codigo {codigo}). Veja as linhas acima. ---")
    except Exception as e:  # noqa: BLE001
        codigo = -1
        _linha(f"--- nao consegui rodar: {e} ---")
    finally:
        try:
            gravar_historico(chave, nome, codigo, tarefa["parar"] or tarefa.get("limite"))
        except Exception:  # noqa: BLE001
            pass
        tarefa.update(rodando=False, codigo=codigo, proc=None)
        if chave in ("imp_entrada", "imp_tudo", "auditar"):
            iniciar_analise()


def iniciar_tarefa(chave):
    if chave not in TAREFAS:
        return {"erro": "tarefa desconhecida"}
    with trava:
        if tarefa["rodando"]:
            return {"erro": f"ja esta rodando: {tarefa['nome']}"}
        tarefa.update(rodando=True, nome=TAREFAS[chave][0], linhas=[], codigo=None, parar=False, limite=False)
    threading.Thread(target=_rodar, args=(chave,), daemon=True).start()
    return {"ok": True}


def parar_tarefa():
    p = tarefa.get("proc")
    if not tarefa["rodando"] or not p:
        return {"ok": True}
    tarefa["parar"] = True
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        else:
            p.terminate()
    except Exception as e:  # noqa: BLE001
        return {"erro": str(e)}
    return {"ok": True}


def lotes():
    if not LOG.exists():
        return []
    with open(LOG, newline="", encoding="utf-8-sig") as f:
        cont = Counter(r["lote"] for r in csv.DictReader(f, delimiter=";"))
    return [{"lote": k, "arquivos": v} for k, v in sorted(cont.items(), reverse=True)]


def desfazer(lote):
    with open(LOG, newline="", encoding="utf-8-sig") as f:
        linhas = list(csv.DictReader(f, delimiter=";"))
    alvo = [r for r in linhas if r["lote"] == lote]
    if not alvo:
        return {"devolvidos": 0, "erro": "lote nao encontrado"}
    devolvidos, falhas = 0, []
    for r in reversed(alvo):
        origem, atual = Path(r["origem"]), Path(r["destino"])
        try:
            if not atual.exists():
                raise ValueError("nao achei o arquivo")
            origem.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(atual), str(livre(origem)))
            devolvidos += 1
        except Exception as e:  # noqa: BLE001
            falhas.append(f"{atual.name}: {e}")
    resto = [r for r in linhas if r["lote"] != lote]
    with open(LOG, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["lote", "quando", "origem", "destino"])
        for r in resto:
            w.writerow([r["lote"], r["quando"], r["origem"], r["destino"]])
    iniciar_analise()
    return {"devolvidos": devolvidos, "falhas": falhas}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _host_ok(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _json(self, obj, code=200):
        corpo = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        if not self._host_ok():
            return self._json({"erro": "host"}, 403)
        p = urlparse(self.path).path
        if p in ("/", "/index.html"):
            corpo = PAGINA.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
        elif p == "/api/status":
            self._json({"analisando": estado["analisando"], "feitos": estado["feitos"], "total": estado["total"],
                        "qtd": len(estado["sugestoes"]), "qtd_dup": len(estado["duplicadas"]), "erro": estado["erro"],
                        "biblioteca": str(estado["biblioteca"]), "lotes": lotes()})
        elif p == "/api/sugestoes":
            with trava:
                self._json(estado["sugestoes"])
        elif p == "/api/duplicadas":
            with trava:
                self._json(estado["duplicadas"])
        elif p == "/api/artistas":
            with trava:
                self._json(estado["artistas"])
        elif p == "/api/curtas":
            with trava:
                self._json(estado["curtas"])
        elif p == "/api/unir":
            with trava:
                self._json(estado["unir"])
        elif p == "/api/artistas_txt":
            self._json(ler_artistas_txt())
        elif p == "/api/visao":
            self._json(visao_geral())
        elif p == "/api/custo":
            try:
                dias = int(parse_qs(urlparse(self.path).query).get("dias", ["30"])[0])
            except ValueError:
                dias = 30
            self._json(uso_custo(min(max(dias, 1), 90)))
        elif p == "/api/audio":
            servir_audio(self, parse_qs(urlparse(self.path).query).get("rel", [""])[0])
        elif p == "/api/tarefa":
            try:
                desde = max(0, int(parse_qs(urlparse(self.path).query).get("desde", ["0"])[0]))
            except ValueError:
                desde = 0
            linhas = tarefa["linhas"]
            self._json({"rodando": tarefa["rodando"], "nome": tarefa["nome"], "codigo": tarefa["codigo"],
                        "total": len(linhas), "linhas": linhas[desde:]})
        else:
            self._json({"erro": "nao existe"}, 404)

    def do_POST(self):
        # cabecalho proprio: impede que outro site mande POST para este painel
        if not self._host_ok() or self.headers.get("X-Sonora") != "1":
            return self._json({"erro": "nao permitido"}, 403)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            dados = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._json({"erro": "json invalido"}, 400)
        p = urlparse(self.path).path
        if p == "/api/analisar":
            iniciar_analise()
            self._json({"ok": True})
        elif p == "/api/aplicar":
            if estado["analisando"]:
                return self._json({"erro": "espere a analise terminar"}, 409)
            self._json(aplicar(dados.get("itens", [])))
        elif p == "/api/ignorar":
            ign = ignorados() | set(dados.get("ids", []))
            IGNORADOS.write_text(json.dumps(sorted(ign), ensure_ascii=False), encoding="utf-8")
            ids = set(dados.get("ids", []))
            with trava:
                estado["sugestoes"] = [s for s in estado["sugestoes"] if s["id"] not in ids]
                estado["duplicadas"] = [s for s in estado["duplicadas"] if s["id"] not in ids]
                estado["curtas"] = [s for s in estado["curtas"] if s["id"] not in ids]
                estado["unir"] = [s for s in estado["unir"] if s["id"] not in ids]
            self._json({"ok": True})
        elif p == "/api/duplicadas/resolver":
            if estado["analisando"]:
                return self._json({"erro": "espere a analise terminar"}, 409)
            self._json(resolver_duplicadas(dados.get("itens", [])))
        elif p == "/api/curtas/mover":
            if estado["analisando"]:
                return self._json({"erro": "espere a analise terminar"}, 409)
            self._json(mover_curtas(dados.get("itens", [])))
        elif p == "/api/unir/aplicar":
            self._json(aplicar_unir(dados.get("itens", [])))
        elif p == "/api/artistas_txt":
            self._json(salvar_artistas_txt(dados.get("texto")))
        elif p == "/api/tarefa/iniciar":
            self._json(iniciar_tarefa(dados.get("qual", "")))
        elif p == "/api/tarefa/parar":
            self._json(parar_tarefa())
        elif p == "/api/desfazer":
            self._json(desfazer(dados.get("lote", "")))
        else:
            self._json({"erro": "nao existe"}, 404)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--biblioteca", default=str(PADRAO))
    ap.add_argument("--porta", type=int, default=8765)
    ap.add_argument("--sem-navegador", action="store_true")
    a = ap.parse_args()
    estado["biblioteca"] = Path(a.biblioteca)
    if not estado["biblioteca"].is_dir():
        sys.exit(f"Pasta nao encontrada: {estado['biblioteca']}")
    iniciar_analise()
    srv = ThreadingHTTPServer(("127.0.0.1", a.porta), Handler)
    url = f"http://127.0.0.1:{a.porta}/"
    print(f"Painel de correcao aberto em {url}  (Ctrl+C para fechar)")
    if not a.sem_navegador:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nFechado.")


if __name__ == "__main__":
    main()
