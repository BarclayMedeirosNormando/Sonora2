"""Move Entrada -> Entrada_Organizada.
- Pasta de artista com nome identico (sem diferenciar maiusculas/acentos de codificacao) ja existe no destino:
  move so os .mp3 para dentro dela (nao sobrescreve; se o arquivo ja existe, pula).
- Nao existe no destino: move a pasta inteira.
Nada e apagado. Pastas vazias restantes ficam na Entrada.
Uso:
  py mover_entrada.py              (simulacao)
  py mover_entrada.py --aplicar    (move de verdade)
  opcoes: --origem "<pasta>" --destino "<pasta>"
"""
import argparse, csv, shutil, unicodedata
from pathlib import Path

ORIGEM = r"G:\Meu Drive\Musicas\Entrada"
DESTINO = r"G:\Meu Drive\Musicas\Entrada_Organizada"


def chave(nome):
    return unicodedata.normalize("NFC", nome).casefold().strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--origem", default=ORIGEM)
    ap.add_argument("--destino", default=DESTINO)
    ap.add_argument("--aplicar", action="store_true")
    a = ap.parse_args()

    org, dst = Path(a.origem), Path(a.destino)
    if not org.is_dir() or not dst.is_dir():
        print("Pasta de origem ou destino nao encontrada.")
        return

    existentes = {chave(p.name): p for p in dst.iterdir() if p.is_dir()}
    log = []
    n_pastas_novas = n_mp3_movidos = n_pulados = n_falhas = n_ignorados = 0

    for pasta in sorted(p for p in org.iterdir() if p.is_dir()):
        mp3s = [f for f in pasta.iterdir() if f.is_file() and f.suffix.lower() == ".mp3"]
        if not mp3s:
            n_ignorados += 1
            log.append((pasta.name, "", "sem_mp3_ignorada", ""))
            continue
        alvo = existentes.get(chave(pasta.name))
        try:
            if alvo is None:
                log.append((pasta.name, "", "pasta_nova", f"{len(mp3s)} mp3"))
                n_pastas_novas += 1
                if a.aplicar:
                    shutil.move(str(pasta), str(dst / pasta.name))
                    existentes[chave(pasta.name)] = dst / pasta.name
            else:
                for f in mp3s:
                    novo = alvo / f.name
                    if novo.exists():
                        n_pulados += 1
                        log.append((pasta.name, f.name, "ja_existe_pulado", ""))
                        continue
                    try:
                        if a.aplicar:
                            shutil.move(str(f), str(novo))
                        n_mp3_movidos += 1
                        log.append((pasta.name, f.name, "movido_para_existente", alvo.name))
                    except Exception as e:
                        n_falhas += 1
                        log.append((pasta.name, f.name, "FALHOU", str(e)))
        except Exception as e:
            n_falhas += 1
            log.append((pasta.name, "", "FALHOU", str(e)))

    modo = "APLICADO" if a.aplicar else "SIMULACAO (nada foi movido)"
    print(f"\n{modo}")
    print(f"Pastas novas (movidas inteiras): {n_pastas_novas}")
    print(f"MP3 movidos para pasta ja existente: {n_mp3_movidos}")
    print(f"MP3 pulados (ja existiam no destino): {n_pulados}")
    print(f"Pastas sem mp3 (ignoradas): {n_ignorados}")
    print(f"Falhas: {n_falhas}")

    with open("mover_entrada_log.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["pasta", "arquivo", "acao", "detalhe"])
        w.writerows(log)
    print("Detalhes em mover_entrada_log.csv")


if __name__ == "__main__":
    main()
