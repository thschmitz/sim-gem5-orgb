#!/usr/bin/env python3
"""Gráficos extras (explicativos) da campanha. Uso: graficos_extras.py [dir_campanha] [dir_saida]"""
import csv, os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

camp = sys.argv[1] if len(sys.argv) > 1 else "resultados/campanha"
out = sys.argv[2] if len(sys.argv) > 2 else "resultados"
PROGS = ["fft", "matmul", "ordenacao"]
NOMES = {"fft": "FFT", "matmul": "matmul", "ordenacao": "ordenação"}
COR = {"fft": "#0072B2", "matmul": "#E69F00", "ordenacao": "#009E73"}
INK, MUTED, GRID = "#222222", "#666666", "#e3e3e3"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
    "xtick.color": INK, "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True})

rows = list(csv.DictReader(open(os.path.join(camp, "tabela.csv"))))
TXT = ("parametro", "nivel", "config", "programa", "saida_confere", "fu_top")
def num(x):
    try: return float(x)
    except ValueError: return float("nan")
for r in rows:
    for k in r:
        if k not in TXT: r[k] = num(r[k])
def serie(param, prog, met):
    return [(r["nivel"], r[met]) for r in rows if r["parametro"] == param and r["programa"] == prog]
def cfg(c, prog, met):
    return [r[met] for r in rows if r["config"] == c and r["programa"] == prog][0]
FIXA = {"width": "4", "branchPred": "TournamentBP", "L1D.size": "32kB"}
TIT = {"width": "Largura do pipeline", "branchPred": "Preditor de desvios", "L1D.size": "Tamanho da L1D"}
def save(fig, nome):
    fig.savefig(os.path.join(out, nome), dpi=150, bbox_inches="tight"); plt.close(fig)
def titulo(fig, t, y=1.02):
    fig.suptitle(t, x=0.01, y=y, ha="left", fontsize=13, fontweight="bold", color=INK)

# 1. média do IPC por nível
fig, axs = plt.subplots(1, 3, figsize=(15, 4.2))
medias = {}
for ax, p in zip(axs, FIXA):
    niv = [n for n, _ in serie(p, "fft", "ipc")]
    ar = [sum(dict(serie(p, q, "ipc"))[n] for q in PROGS) / 3 for n in niv]
    ha = [3 / sum(1 / dict(serie(p, q, "ipc"))[n] for q in PROGS) for n in niv]
    medias[p] = (niv, ar, ha)
    f = ar[niv.index(FIXA[p])]
    cols = ["#0072B2" if n == FIXA[p] else "#9ec5e0" for n in niv]
    ax.bar(range(len(niv)), ar, 0.6, color=cols)
    ax.plot(range(len(niv)), ha, "o--", color=INK, ms=5, lw=1.2, label="média harmônica")
    for i, v in enumerate(ar):
        ax.text(i, v + 0.015, "%.3f\n(%+.1f%%)" % (v, (v / f - 1) * 100), ha="center", va="bottom", fontsize=8)
    ax.set_xticks(range(len(niv))); ax.set_xticklabels(niv); ax.set_ylim(0, max(ar) * 1.28)
    ax.set_title("%s (fixa em azul escuro)" % TIT[p], loc="left", fontsize=10); ax.set_ylabel("IPC médio dos 3 programas")
axs[0].legend(frameon=False, loc="lower right")
titulo(fig, "Média do IPC por nível, com a variação em relação à fixa")
save(fig, "extra_media_ipc.png")

# 2. ganho da média por dobra de recurso
pares = []
for p, ns in (("width", [("2", "4"), ("3", "6"), ("4", "8")]), ("L1D.size", [("4kB", "8kB"), ("8kB", "16kB"), ("16kB", "32kB"), ("32kB", "64kB"), ("64kB", "128kB")])):
    niv, ar, _ = medias[p]; d = dict(zip(niv, ar))
    for a, b in ns:
        if a not in d or b not in d: continue
        pares.append(("%s: %s → %s" % ("largura" if p == "width" else "L1D", a, b), (d[b] / d[a] - 1) * 100,
                      "#0072B2" if p == "width" else "#E69F00"))
fig, ax = plt.subplots(figsize=(8.5, 4.2))
ax.barh(range(len(pares)), [x[1] for x in pares], 0.6, color=[x[2] for x in pares])
for i, x in enumerate(pares): ax.text(max(x[1], 0) + 0.3, i, "%+.1f%%" % x[1], va="center", fontsize=9)
ax.set_yticks(range(len(pares))); ax.set_yticklabels([x[0] for x in pares]); ax.invert_yaxis()
ax.set_xlabel("ganho no IPC médio ao dobrar o recurso"); ax.set_xlim(min(0, min(x[1] for x in pares) - 1), 21)
titulo(fig, "Custo-benefício: o que cada dobra de recurso rende", 1.0)
save(fig, "extra_ganho_por_dobra.png")
for p in medias: print(p, medias[p])

# 3. working set vs hierarquia
fig, ax = plt.subplots(figsize=(10, 4.4))
ws = [("FFT: laço das borboletas (X + twiddles)", 96, COR["fft"]), ("FFT: total alocado", 176, "#7fb6d9"),
      ("matmul: coluna de B reaproveitada", 10, COR["matmul"]), ("matmul: A + B + C", 300, "#f2c777"),
      ("ordenação: vetor de 100 mil int", 400, COR["ordenacao"])]
ax.barh(range(len(ws)), [w[1] for w in ws], 0.6, color=[w[2] for w in ws]); ax.set_xscale("log")
for nome, x, lab in (("L1D 32 kB", 32, 0), ("L2 256 kB", 256, 0), ("L3 2 MB", 2048, 0)):
    ax.axvline(x, color=INK, ls="--", lw=1); ax.text(x * 1.05, -0.62, nome, fontsize=9, va="bottom")
for i, w in enumerate(ws): ax.text(w[1] * 1.08, i, "%d kB" % w[1], va="center", fontsize=9)
ax.set_yticks(range(len(ws))); ax.set_yticklabels([w[0] for w in ws]); ax.invert_yaxis(); ax.set_ylim(len(ws) - 0.4, -0.9)
ax.set_xlim(5, 5000); ax.set_xlabel("tamanho (kB, escala logarítmica)")
titulo(fig, "Working set de cada programa contra a hierarquia de caches da fixa", 1.0)
save(fig, "extra_working_set.png")

# 4. matmul: conflito na L1D
fig, axs = plt.subplots(1, 2, figsize=(12, 4.2))
tams = [int(n[:-2]) for n, _ in serie("L1D.size", "matmul", "miss_l1d")]; assoc = 8; passo_linhas = 10; nt = len(tams)
from math import gcd
disp = []
for t in tams:
    sets = t * 1024 // (64 * assoc); disp.append((sets // gcd(passo_linhas, sets)) * assoc)
ax = axs[0]
ax.bar(range(nt), disp, 0.6, color=["#c7c7c7" if d < 160 else COR["matmul"] for d in disp])
ax.axhline(160, color=INK, ls="--", lw=1); ax.text(-0.4, 166, "160 linhas necessárias (uma por linha de B)", fontsize=9)
for i, d in enumerate(disp): ax.text(i, d + 5, str(d), ha="center", fontsize=9)
ax.set_xticks(range(nt)); ax.set_xticklabels(["%d kB" % t for t in tams]); ax.set_ylabel("linhas de cache que a coluna de B alcança")
ax.set_title("Cálculo: stride de 640 B cai em poucos conjuntos", loc="left", fontsize=10)
ax = axs[1]
m = [v for _, v in serie("L1D.size", "matmul", "miss_l1d")]
ax.bar(range(nt), m, 0.6, color=["#c7c7c7" if d < 160 else COR["matmul"] for d in disp])
for i, v in enumerate(m): ax.text(i, v + 1, "%.1f%%" % v, ha="center", fontsize=9)
ax.set_xticks(range(nt)); ax.set_xticklabels(["%d kB" % t for t in tams]); ax.set_ylabel("miss rate da L1D (%)")
ax.set_title("Medido no gem5", loc="left", fontsize=10)
titulo(fig, "matmul: por que a L1D de 32 kB é o degrau", 1.0)
save(fig, "extra_matmul_conflito.png")

# 5. heatmap de pressão na fixa
import numpy as np
mets = [("rob_full_pk", "ROB cheio"), ("iq_full_pk", "IQ cheia"), ("lq_full_pk", "LQ cheia"), ("sq_full_pk", "SQ cheia"),
        ("reg_full_pk", "sem registrador"), ("fu_full_pk", "FU ocupada")]
M = np.array([[cfg("fixa", p, m) for m, _ in mets] for p in PROGS])
fig, ax = plt.subplots(figsize=(9, 3.4)); ax.grid(False)
ax.imshow(np.log10(M + 1), cmap="Blues", aspect="auto", vmin=0, vmax=3.2)
for i in range(3):
    for j in range(len(mets)):
        ax.text(j, i, "%.0f" % M[i, j] if M[i, j] >= 1 else "%.2f" % M[i, j], ha="center", va="center",
                color="white" if np.log10(M[i, j] + 1) > 1.9 else INK, fontsize=10)
ax.set_xticks(range(len(mets))); ax.set_xticklabels([n for _, n in mets]); ax.set_yticks(range(3)); ax.set_yticklabels([NOMES[p] for p in PROGS])
for s in ax.spines.values(): s.set_visible(False)
titulo(fig, "Onde cada programa trava na fixa (eventos por 1000 ciclos; cor em escala log)", 1.04)
save(fig, "extra_pressao_fixa.png")

# 6. pressão × largura
fig, axs = plt.subplots(1, 4, figsize=(16, 3.8))
nl = [n for n, _ in serie("width", "fft", "ipc")]
for ax, (m, n) in zip(axs, [("fu_full_pk", "FU ocupada (/1000 ciclos)"), ("reg_full_pk", "sem registrador (/1000 ciclos)"),
                             ("rob_full_pk", "ROB cheio (/1000 ciclos)"), ("busca_por_commit", "instruções buscadas por comitada")]):
    for p in PROGS:
        s = serie("width", p, m); ax.plot(range(len(nl)), [v for _, v in s], "-o", color=COR[p], ms=6, mec="white", label=NOMES[p])
    ax.set_xticks(range(len(nl))); ax.set_xticklabels(nl); ax.set_xlabel("largura"); ax.set_title(n, loc="left", fontsize=10)
    ax.axvline(nl.index(FIXA["width"]), color=MUTED, ls=":", lw=1)
axs[0].legend(frameon=False)
titulo(fig, "O que satura quando a largura aumenta", 1.03)
save(fig, "extra_largura_pressao.png")

# 7. erro do preditor × IPC
fig, axs = plt.subplots(1, 3, figsize=(15, 4.2))
for ax, p in zip(axs, PROGS):
    e = serie("branchPred", p, "erro_bp_commit"); i = serie("branchPred", p, "ipc")
    ax.scatter([v for _, v in e], [v for _, v in i], s=70, color=COR[p], zorder=3, edgecolor="white")
    for k, ((n, x), (_, y)) in enumerate(zip(e, i)):
        ax.annotate(n.replace("BP", ""), (x, y), textcoords="offset points", xytext=(6, 6 + 11 * (k % 3 if p == "matmul" and n != "LTAGE" else 0)), fontsize=9)
    ax.set_xlabel("erro do preditor (% dos desvios comitados)"); ax.set_ylabel("IPC"); ax.set_title(NOMES[p], loc="left", fontsize=10)
    xs = [v for _, v in e]; ys = [v for _, v in i]; dx = (max(xs) - min(xs)) or 1; dy = (max(ys) - min(ys)) or 0.05
    ax.set_xlim(min(xs) - dx * .25, max(xs) + dx * .35); ax.set_ylim(min(ys) - dy * .4, max(ys) + dy * .5)
titulo(fig, "Menos erro de predição, mais IPC (cada ponto é um preditor)", 1.03)
save(fig, "extra_erro_vs_ipc.png")

# 7b. a métrica antiga do preditor (na busca) x a corrigida (no commit)
fig, axs = plt.subplots(1, 2, figsize=(12, 4.0))
ax = axs[0]
ax.plot(range(len(nl)), [v for _, v in serie("width", "ordenacao", "erro_bp_commit")], "-o", color=COR["ordenacao"], ms=7, mec="white",
        label="sobre os desvios comitados (correta)")
ax.plot(range(len(nl)), [v for _, v in serie("width", "ordenacao", "erro_bp")], "--o", color=MUTED, ms=6, mec="white",
        label="sobre os desvios buscados (antiga)")
ax.set_xticks(range(len(nl))); ax.set_xticklabels(nl); ax.set_xlabel("largura"); ax.set_ylabel("erro do preditor (%)")
ax.set_ylim(0, None); ax.legend(frameon=False, loc="lower left"); ax.set_title("ordenação, mesmo preditor (Tournament)", loc="left", fontsize=10)
ax = axs[1]
for p in PROGS:
    ax.plot(range(len(nl)), [v for _, v in serie("width", p, "busca_por_commit")], "-o", color=COR[p], ms=7, mec="white", label=NOMES[p])
ax.axhline(1, color=MUTED, lw=1)
ax.set_xticks(range(len(nl))); ax.set_xticklabels(nl); ax.set_xlabel("largura"); ax.set_ylabel("instruções buscadas por instrução comitada")
ax.set_ylim(0, None); ax.legend(frameon=False); ax.set_title("trabalho especulativo jogado fora", loc="left", fontsize=10)
titulo(fig, "A taxa de erro antiga caía com a largura porque o denominador incluía o caminho errado", 1.03)
save(fig, "extra_erro_busca_commit.png")

# 8. miss por nível × tamanho da L1D
fig, axs = plt.subplots(1, 3, figsize=(15, 4.0))
nc = [n for n, _ in serie("L1D.size", "fft", "ipc")]
for ax, p in zip(axs, PROGS):
    for m, l, c in (("l1d_mpki", "L1D", "#56B4E9"), ("l2_mpki", "L2", "#0072B2"), ("l3_mpki", "L3", "#003d5c")):
        s = serie("L1D.size", p, m); ax.plot(range(len(nc)), [v for _, v in s], "-o", color=c, ms=6, mec="white", label=l)
    ax.set_xticks(range(len(nc))); ax.set_xticklabels(nc); ax.set_title(NOMES[p], loc="left", fontsize=10)
    ax.set_ylabel("misses por 1000 instruções"); ax.set_xlabel("tamanho da L1D"); ax.axvline(nc.index(FIXA["L1D.size"]), color=MUTED, ls=":", lw=1)
    ax.set_ylim(bottom=0)
axs[0].legend(frameon=False)
titulo(fig, "Misses por 1000 instruções em cada nível de cache conforme o tamanho da L1D", 1.03)
save(fig, "extra_miss_hierarquia.png")

# 9. custo da simulação
fig, axs = plt.subplots(1, 2, figsize=(12, 4.0))
ax = axs[0]
host = [cfg("fixa", p, "host_s") for p in PROGS]; sim = [cfg("fixa", p, "tempo_ms") for p in PROGS]
ax.bar(range(3), [h / 60 for h in host], 0.55, color=[COR[p] for p in PROGS])
for i, (h, s) in enumerate(zip(host, sim)): ax.text(i, h / 60 + .05, "%.1f min\n(%.1f ms simul.)" % (h / 60, s), ha="center", fontsize=9)
ax.set_xticks(range(3)); ax.set_xticklabels([NOMES[p] for p in PROGS]); ax.set_ylabel("tempo de relógio da simulação (min)"); ax.set_ylim(0, max(host) / 60 * 1.3)
ax.set_title("Uma simulação na fixa", loc="left", fontsize=10)
ax = axs[1]
fat = [h / (s / 1000) for h, s in zip(host, sim)]
ax.bar(range(3), fat, 0.55, color=[COR[p] for p in PROGS]); ax.axhline(100000, color=INK, ls="--", lw=1)
ax.text(2.4, 100000 * 1.04, "teto citado no enunciado: 100 000×", ha="right", fontsize=9)
for i, v in enumerate(fat): ax.text(i, v + 2000, "%.0f×" % v, ha="center", fontsize=9)
ax.set_xticks(range(3)); ax.set_xticklabels([NOMES[p] for p in PROGS]); ax.set_ylabel("tempo de simulação ÷ tempo simulado"); ax.set_ylim(0, 115000)
ax.set_title("Fator de lentidão (4 simulações em paralelo)", loc="left", fontsize=10)
titulo(fig, "Por que simular é lento", 1.0)
save(fig, "extra_custo_simulacao.png")
print("host", host, "fator", fat)

# 10. decomposição base -> fixa
fig, ax = plt.subplots(figsize=(8.5, 4.2))
w = 0.34
a = [cfg("base", p, "tempo_ms") / cfg("fixa__width-2", p, "tempo_ms") for p in PROGS]
b = [cfg("fixa__width-2", p, "tempo_ms") / cfg("fixa", p, "tempo_ms") for p in PROGS]
ax.bar([i - w / 2 for i in range(3)], [(x - 1) * 100 for x in a], w - 0.03, color="#9ec5e0", label="SQ 12→24, regs FP 96→144, IQ 32→64 (largura 2)")
ax.bar([i + w / 2 for i in range(3)], [(x - 1) * 100 for x in b], w - 0.03, color="#0072B2", label="largura 2 → 4")
for i in range(3):
    ax.text(i - w / 2, (a[i] - 1) * 100 + .4, "%+.1f%%" % ((a[i] - 1) * 100), ha="center", fontsize=9)
    ax.text(i + w / 2, (b[i] - 1) * 100 + .4, "%+.1f%%" % ((b[i] - 1) * 100), ha="center", fontsize=9)
ax.set_xticks(range(3)); ax.set_xticklabels([NOMES[p] for p in PROGS]); ax.set_ylabel("redução do tempo (speedup − 1, %)"); ax.set_ylim(0, 34)
ax.legend(frameon=False, loc="upper right", fontsize=8)
titulo(fig, "De onde vem o ganho base → fixa (em duas etapas)", 1.0)
save(fig, "extra_decomposicao_fixa.png")
print("decomp", a, b)
