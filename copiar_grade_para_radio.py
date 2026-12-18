"""Copia para a radio SO as musicas que a grade nova vai usar (lista de grade_simulacao_escolhidas.json).
Origem : G:\\Meu Drive\\Musicas\\Entrada_Organizada\\<Artista>\\<arquivo>
Destino: C:\\ProjetosClaude\\Radio\\musicas\\Entrada_Organizada\\<Artista>\\<arquivo>
Nao apaga nada e nao sobrescreve (pula o que ja existe com o mesmo tamanho).
Uso:  py copiar_grade_para_radio.py              (simulacao: conta e confere)
      py copiar_grade_para_radio.py --aplicar    (copia de verdade; pode parar e rodar de novo)
"""
import argparse, csv, json, shutil, sys, time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ORIGEM = Path(r"G:\Meu Drive\Musicas\Entrada_Organizada")
DESTINO = Path(r"C:\ProjetosClaude\Radio\musicas\Entrada_Organizada")


def copiar(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part")
    try:
        shutil.copy2(src, tmp)
    except Exception:
        with open(src, "rb") as fi, open(tmp, "wb") as fo:      # Drive for desktop as vezes recusa copy2
            shutil.copyfileobj(fi, fo, 1024 * 1024)
    tmp.replace(dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--aplicar", action="store_true")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    lista = json.loads((AQUI / "grade_simulacao_escolhidas.json").read_text(encoding="utf-8"))
    rel = sorted({x for v in lista.values() for x in v})
    print("Musicas diferentes na grade:", len(rel))
    if not ORIGEM.is_dir():
        print("Nao achei", ORIGEM); return
    ja = faltam = falhas = 0
    gb = 0.0
    log = []
    for i, r in enumerate(rel, 1):
        src, dst = ORIGEM / r, DESTINO / r
        if not src.exists():
            faltam += 1; log.append((r, "NAO_ACHEI_NA_ORIGEM")); continue
        tam = src.stat().st_size
        if dst.exists() and dst.stat().st_size == tam:
            ja += 1; continue
        gb += tam / 1e9
        if a.aplicar:
            try:
                copiar(src, dst)
                log.append((r, "copiado"))
            except Exception as e:
                falhas += 1; log.append((r, "FALHOU: " + str(e)[:100]))
        else:
            log.append((r, "copiaria"))
        if a.aplicar and i % 100 == 0:
            print(f"  {i}/{len(rel)}", flush=True)
    with open(AQUI / "copiar_grade_para_radio_log.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";"); w.writerow(["arquivo", "acao"]); w.writerows(log)
    print(("APLICADO" if a.aplicar else "SIMULACAO (nada foi copiado)"))
    print(f"Ja existem no destino: {ja}")
    print(f"A copiar / copiadas: {len([l for l in log if l[1] in ('copiaria','copiado')])}  (~{gb:.1f} GB)")
    print(f"Nao achei na origem: {faltam}")
    print(f"Falhas: {falhas}")
    print("Detalhes em copiar_grade_para_radio_log.csv")


if __name__ == "__main__":
    main()
