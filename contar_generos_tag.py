# Conta quantos MP3 tem a tag de genero (ID3) preenchida.
# Uso:  py contar_generos_tag.py            -> amostra de 3000 musicas (rapido)
#       py contar_generos_tag.py tudo       -> todas (pode demorar bastante)
#       py contar_generos_tag.py "G:\Outra\Pasta"   -> outra pasta (amostra)
import os, sys, random
from collections import Counter
try:
    from mutagen.easyid3 import EasyID3
except ImportError:
    sys.exit("Falta o mutagen. Rode:  py -m pip install mutagen")

PASTA = r"G:\Meu Drive\Musicas\Sonora_Musicas"
tudo = False
for a in sys.argv[1:]:
    if a.lower() == "tudo": tudo = True
    else: PASTA = a

print("Listando arquivos em", PASTA, "...")
arqs = [os.path.join(r, f) for r, _, fs in os.walk(PASTA) for f in fs if f.lower().endswith(".mp3")]
print(f"{len(arqs):,} MP3 encontrados")
if not arqs: sys.exit()
if not tudo and len(arqs) > 3000:
    random.seed(1); arqs = random.sample(arqs, 3000)
    print("Analisando amostra de 3.000 (use 'tudo' para todas)")

com = sem = erro = 0
gen = Counter()
for i, p in enumerate(arqs, 1):
    try:
        g = EasyID3(p).get("genre", [])
        g = [x.strip() for x in g if x and x.strip()]
        if g: com += 1; gen[g[0]] += 1
        else: sem += 1
    except Exception:
        erro += 1   # sem tag ID3 ou arquivo ilegivel
    if i % 500 == 0: print(f"  {i}/{len(arqs)}...")

n = len(arqs)
print(f"\nCom genero na tag : {com:,} ({com*100/n:.1f}%)")
print(f"Sem genero na tag : {sem+erro:,} ({(sem+erro)*100/n:.1f}%)  [sem tag/ilegivel: {erro:,}]")
print("\nGeneros mais comuns:")
for g, c in gen.most_common(15): print(f"  {c:>6,}  {g}")
