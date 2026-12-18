"""Copia do Sonora_Musicas o que esta CERTO (Artista\\Artista - Musica.mp3) para outra pasta.
COPIA (nao move, nao apaga nada) e nunca sobrescreve o que ja existe no destino.

NAO copia (e anota o motivo em copiar_organizados_pulados.csv):
  - pasta numerada ("Artista 01", "Piseiro 02") ou com "Parte NN" / "www"
  - arquivo com "-Parte NN" ou "(www...)" no nome (sobra de pack)
  - arquivo que nao comeca com "<pasta> - " ou que nao e .mp3
  - arquivo com 3 partes ("Pasta - Algo - Outro"): sinal de nome trocado
  - "pasta = nome da musica": depois de "Pasta - " vem varios artistas conhecidos diferentes
      (ex.: pasta "A Volta" com "A Volta - Roberto Carlos.mp3" e "A Volta - Reginaldo Rossi.mp3")
  - pasta que nao e artista conhecido (precisa estar em etapa1_nomes\\saida\\artistas.json com foto)

  py copiar_organizados.py "G:\\Meu Drive\\Musicas\\Entrada_Organizada"             -> so mostra
  py copiar_organizados.py "G:\\Meu Drive\\Musicas\\Entrada_Organizada" --aplicar   -> copia
  py copiar_organizados.py --auditar "G:\\Meu Drive\\Musicas\\Entrada_Organizada"   -> NAO copia nada: lista o que
        ja esta la e viola as regras (para voce revisar) em auditoria_pasta.csv
  opcoes: --origem "G:\\outra"   --incluir-desconhecidos (nao exige artista conhecido)
"""
import csv, json, re, shutil, sys, unicodedata
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ORIGEM = Path(r"G:\Meu Drive\Musicas\Sonora_Musicas")
BANCO = AQUI / "etapa1_nomes" / "saida" / "artistas.json"
NUMERADA = re.compile(r"(\s0\d\s*$)|(parte\s*\d)|(www\.)", re.I)   # "Piseiro 01", "X-Parte 02"; nao pega "U2", "Maroon 5"
PACK = re.compile(r"(parte\s*\d)|(www\.)", re.I)


def chave(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def chave_art(s):
    """Chave para comparar nomes de artista: sem acento, '&' = 'e', sem 'The' no inicio."""
    k = chave(str(s).replace("&", " e "))
    return k[4:] if k.startswith("the ") else k


def sem_pack(t):
    t = re.sub(r"\(?www\.[^)]*\)?", "", t, flags=re.I)
    t = re.sub(r"\s*-?\s*Parte\s*\d+", "", t, flags=re.I)
    return t.strip(" -")


def carregar_conhecidos():
    if not BANCO.exists():
        return None
    banco = json.loads(BANCO.read_text(encoding="utf-8"))
    ks = {}   # chave do artista -> quantidade de faixas (para saber quem e o artista "maior")
    for k, v in banco.items():
        if v.get("status") in ("ok", "sem-genero") and v.get("foto"):
            n = int(v.get("faixas") or 0)
            for nome in (k, v.get("nome")):
                if nome:
                    ks[chave_art(nome)] = max(n, ks.get(chave_art(nome), 0))
    return ks


def copiar_arquivo(f, dest):
    """Copia f -> dest. Se a copia nativa do Windows falhar (comum no Drive), copia lendo/gravando."""
    try:
        shutil.copy2(f, dest)
        return
    except OSError:
        pass
    with open(f, "rb") as a, open(dest, "wb") as b:
        shutil.copyfileobj(a, b, 1024 * 1024)
    try:
        shutil.copystat(f, dest)
    except OSError:
        pass


def motivo(pasta, nome, conhecidos):
    """Devolve o motivo para NAO usar o arquivo, ou None se esta tudo certo."""
    if NUMERADA.search(pasta):
        return "pasta numerada"
    if not nome.lower().endswith(".mp3"):
        return "nao e mp3"
    stem = nome[:-4]
    if PACK.search(stem):
        return "marca de pack (Parte/www) no nome"
    seg = stem.split(" - ")
    if len(seg) < 2 or chave_art(seg[0]) != chave_art(pasta):
        return "nome nao comeca com a pasta"
    if conhecidos is not None:
        kp = chave_art(pasta)
        if len(seg) >= 3 and chave_art(seg[1]) != kp and chave_art(seg[1]) in conhecidos:
            return "3 partes no nome (2o trecho e outro artista)"
        if kp not in conhecidos:
            return "pasta nao e artista conhecido"
    return None


def pasta_invertida(pasta, nomes, conhecidos):
    """True se a pasta parece ser o NOME DE UMA MUSICA: na MAIORIA dos arquivos, o que vem depois de
    'Pasta - ' e um artista conhecido diferente (ex.: pasta 'A Volta' com 'A Volta - Roberto Carlos.mp3'
    e 'A Volta - Reginaldo Rossi.mp3'). Artista de verdade com centenas de musicas nao entra aqui."""
    if conhecidos is None:
        return False
    kp = chave_art(pasta)
    restos = []
    for n in nomes:
        if not n.lower().endswith(".mp3"):
            continue
        seg = n[:-4].split(" - ")
        if len(seg) >= 2 and chave_art(seg[0]) == kp:
            restos.append(chave_art(sem_pack(" - ".join(seg[1:]))))
    if not restos:
        return False
    achados = [r for r in restos if r and r != kp and r in conhecidos]
    distintos = set(achados)
    frac = len(achados) / len(restos)
    return (len(distintos) >= 2 and frac >= 0.6) or (len(restos) == 1 and len(distintos) == 1)


def main():
    argv = sys.argv[1:]
    aplicar = "--aplicar" in argv
    auditar = "--auditar" in argv
    desconhecidos = "--incluir-desconhecidos" in argv
    origem = ORIGEM
    if "--origem" in argv:
        i = argv.index("--origem")
        origem = Path(argv[i + 1])
        del argv[i:i + 2]
    pos = [a for a in argv if not a.startswith("--")]
    if not pos:
        sys.exit('Informe a pasta. Ex.: py copiar_organizados.py "G:\\Meu Drive\\Musicas\\Entrada_Organizada"')
    alvo_raiz = Path(pos[0])
    conhecidos = carregar_conhecidos()
    if conhecidos is None:
        print("AVISO: artistas.json nao encontrado; vou aplicar so as regras de nome (menos seguro).")
    elif desconhecidos:
        conhecidos_regra = conhecidos
    base = alvo_raiz if auditar else origem
    if not base.exists():
        sys.exit(f"Pasta nao encontrada: {base}")
    if not auditar and (alvo_raiz.resolve() == origem.resolve() or origem.resolve() in alvo_raiz.resolve().parents):
        sys.exit("O destino nao pode ser a propria origem nem ficar dentro dela.")

    cont = {}
    ok = ja = 0
    bytes_ = 0
    pulados = []
    pastas_ok = set()
    falhas = []
    for pasta in sorted(p for p in base.iterdir() if p.is_dir()):
        arquivos = [f for f in pasta.iterdir() if f.is_file()]
        inv = (not NUMERADA.search(pasta.name)) and pasta_invertida(pasta.name, [f.name for f in arquivos], conhecidos)
        for f in arquivos:
            m = motivo(pasta.name, f.name, conhecidos)
            if m is None and inv:
                m = "pasta parece nome de musica (varios artistas no resto)"
            if m == "pasta nao e artista conhecido" and desconhecidos:
                m = None
            if m:
                cont[m] = cont.get(m, 0) + 1
                pulados.append((m, pasta.name, f.name))
                continue
            if auditar:
                continue
            dest = alvo_raiz / pasta.name / f.name
            tam = f.stat().st_size
            if dest.exists():
                try:
                    completo = dest.stat().st_size == tam
                except OSError:
                    completo = False
                if completo:
                    ja += 1
                    continue          # ja esta la e inteiro
                # existe mas incompleto (copia interrompida): refaz
            if aplicar:
                try:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    copiar_arquivo(f, dest)
                except Exception as e:
                    falhas.append((pasta.name, f.name, str(e)[:120]))
                    print(f"  FALHOU: {pasta.name}\\{f.name} -> {str(e)[:80]}", flush=True)
                    continue
            ok += 1
            pastas_ok.add(pasta.name)
            bytes_ += tam
            if aplicar and ok % 200 == 0:
                print(f"  {ok} copiadas...", flush=True)
    saida = AQUI / ("auditoria_pasta.csv" if auditar else "copiar_organizados_pulados.csv")
    with open(saida, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["motivo", "pasta", "arquivo"])
        w.writerows(pulados)
    if auditar:
        print(f"AUDITORIA de {alvo_raiz}: {len(pulados)} arquivo(s) fora das regras (nada foi alterado).")
    else:
        print(f"{'Copiadas' if aplicar else 'A copiar'}: {ok} musicas de {len(pastas_ok)} artistas ({bytes_/1024**3:.2f} GB) | ja existiam no destino: {ja}")
        print(f"Puladas: {len(pulados)}")
    for k, v in sorted(cont.items(), key=lambda x: -x[1]):
        print(f"   {v:>7}  {k}")
    if falhas:
        fa = AQUI / "copiar_organizados_falhas.csv"
        with open(fa, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(["pasta", "arquivo", "erro"])
            w.writerows(falhas)
        print(f"ATENCAO: {len(falhas)} arquivo(s) nao puderam ser copiados. Lista em {fa}")
        print("Rode o mesmo comando de novo mais tarde: ele tenta so o que faltou.")
    print("Detalhes em", saida)
    if not auditar and not aplicar:
        print("\n(so mostrei. Para copiar, repita o comando com --aplicar)")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    main()
