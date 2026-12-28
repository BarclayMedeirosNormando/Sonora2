"""Descobre as musicas mais tocadas de cada artista (popularidade no Deezer, gratis e sem chave)
para a secao "Mais tocadas" da pagina do artista.

    py buscar_populares.py                    # so os artistas que ainda faltam (sem limite de tempo)
    py buscar_populares.py --max-minutos 4    # para depois de 4 min e continua na proxima vez
    py buscar_populares.py --refazer          # consulta todos de novo

Grava em saida/populares.json {chave do artista: [titulos em ordem]}. O exportar.py cruza com
as musicas que existem na biblioteca. Pode parar com Ctrl+C: o que ja foi feito fica salvo.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import buscar_artistas as ba

PAUSA = 0.15


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", default="saida")
    ap.add_argument("--max-minutos", type=float, default=0, help="0 = sem limite")
    ap.add_argument("--refazer", action="store_true")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    saida = Path(a.saida)
    arq = saida / "populares.json"
    banco = json.loads((saida / "artistas.json").read_text(encoding="utf-8"))
    pop = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() and not a.refazer else {}
    falta = [(k, v) for k, v in banco.items() if v.get("deezer_id") and k not in pop]
    falta.sort(key=lambda x: -(x[1].get("faixas") or 0))      # os com mais musicas primeiro
    print(f"Mais tocadas: {len(pop)} artistas prontos, {len(falta)} faltando")

    def salvar():
        tmp = arq.with_suffix(".tmp")
        tmp.write_text(json.dumps(pop, ensure_ascii=False), encoding="utf-8")
        tmp.replace(arq)

    inicio, feitos, falhas = time.time(), 0, 0
    try:
        for k, v in falta:
            if a.max_minutos and time.time() - inicio > a.max_minutos * 60:
                print("Tempo desta rodada acabou; continua na proxima.")
                break
            d = ba.http_get(f"https://api.deezer.com/artist/{v['deezer_id']}/top?limit=50")
            time.sleep(PAUSA)
            if d and (d.get("error") or {}).get("code") == 4:   # muitas consultas: espera e deixa para a proxima
                time.sleep(5)
                continue
            if d is None or "data" not in d:
                falhas += 1
                if falhas >= 8:
                    print("Muitas falhas seguidas (internet?); continua na proxima.")
                    break
                continue
            falhas = 0
            pop[k] = [t.get("title") or "" for t in d["data"]]
            feitos += 1
            if feitos % 25 == 0:
                salvar()
                print(f"  {feitos}/{len(falta)}  {v.get('nome')}")
    except KeyboardInterrupt:
        print("\nInterrompido - o que ja foi feito fica salvo.")
    salvar()
    print(f"Pronto: {feitos} artistas nesta rodada, {len(pop)} no total.")


if __name__ == "__main__":
    main()
