#!/usr/bin/env python3
"""Gera os gráficos da campanha a partir de resultados/campanha/tabela.csv.
Uso: gerar_graficos.py [dir_campanha] [dir_saida]"""
import csv, os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

camp = sys.argv[1] if len(sys.argv) > 1 else "resultados/campanha"
out = sys.argv[2] if len(sys.argv) > 2 else "resultados"
os.makedirs(out, exist_ok=True)

PROGS = ["fft", "matmul", "ordenacao"]
COR = {"fft": "#0072B2", "matmul": "#E69F00", "ordenacao": "#009E73"}
INK, MUTED, GRID = "#222222", "#666666", "#e3e3e3"
plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
    "xtick.color": INK, "ytick.color": INK, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8, "axes.axisbelow": True, "figure.dpi": 100,
})

rows = list(csv.DictReader(open(os.path.join(camp, "tabela.csv"))))
def num(x):
    try: return float(x)
    except ValueError: return float("nan")
for r in rows:
    for k, v in r.items():
        if k not in ("parametro", "nivel", "config", "programa", "saida_confere", "fu_top"):
            r[k] = num(v)

def get(param, prog, metric):
    return [(r["nivel"], r[metric]) for r in rows if r["parametro"] == param and r["programa"] == prog]

def base(prog, metric, cfg="base"):
    return [r[metric] for r in rows if r["config"] == cfg and r["programa"] == prog][0]

PARAMS = [
    ("width", "Largura do pipeline (width)", "largura (instruções/ciclo)", "linha",
     ("fu_full_pk", "Unidade funcional ocupada (eventos / 1k ciclos)")),
    ("branchPred", "Preditor de desvios", "preditor", "barra",
     ("erro_bp_commit", "Erro do preditor (% dos desvios comitados)")),
    ("L1D.size", "Tamanho da L1 de dados", "tamanho da L1D", "linha",
     ("miss_l1d", "Miss rate L1D (%)")),
]
NOMES = {"fft": "FFT", "matmul": "matmul", "ordenacao": "ordenação"}

def marca_fixa(ax, niveis, fixa, bar=False):
    i = niveis.index(fixa)
    if bar:
        ax.get_xticklabels()[i].set_fontweight("bold")
    else:
        ax.axvline(i, color=MUTED, ls=":", lw=1)

def fixa_nivel(param):
    return [r["nivel"] for r in rows if r["parametro"] == param and r["config"] == "fixa"][0]

for param, titulo, xlabel, tipo, (mmet, mlabel) in PARAMS:
    niveis = [n for n, _ in get(param, "fft", "ipc")]
    fx = fixa_nivel(param)
    fig, axs = plt.subplots(1, 3, figsize=(15, 4.4))
    paineis = [("ipc", "IPC"), ("tempo_ms", "Tempo de execução (ms)"), (mmet, mlabel)]
    for ax, (met, lab) in zip(axs, paineis):
        x = list(range(len(niveis)))
        for k, p in enumerate(PROGS):
            ys = [v for _, v in get(param, p, met)]
            if tipo == "linha":
                ax.plot(x, ys, "-o", color=COR[p], lw=2, ms=7, mec="white", mew=1.5, label=NOMES[p])
            else:
                w = 0.26
                ax.bar([i + (k - 1) * w for i in x], ys, w - 0.03, color=COR[p], label=NOMES[p])
        if met == "ipc":   # média aritmética dos 3 programas (o enunciado pede a média por nível)
            med = [sum(dict(get(param, p, "ipc"))[n] for p in PROGS) / 3 for n in niveis]
            ax.plot(x, med, "--", color=INK, lw=1.4, label="média")
        ax.set_xticks(x); ax.set_xticklabels(niveis)
        ax.set_xlabel(xlabel); ax.set_ylabel(lab)
        if met in ("ipc", "tempo_ms") or tipo == "barra":
            lo = ax.get_ylim()[0]
            ax.set_ylim(bottom=0)
        marca_fixa(ax, niveis, fx, bar=(tipo == "barra"))
    axs[0].set_ylim(0, axs[0].get_ylim()[1] * 1.25)
    axs[0].legend(frameon=False, loc="upper center", ncol=4, fontsize=9, columnspacing=1.0, handlelength=1.6)
    fig.suptitle("%s  —  nível da configuração fixa: %s" % (titulo, fx), x=0.01, ha="left",
                 fontsize=13, fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    nome = "campanha_%s.png" % param.replace(".", "_")
    fig.savefig(os.path.join(out, nome), dpi=150); plt.close(fig)

# --- base -> fixa
fig, axs = plt.subplots(1, 3, figsize=(13, 4.2))
x = range(len(PROGS))
for ax, (met, lab) in zip(axs, [("ipc", "IPC"), ("tempo_ms", "Tempo (ms)"), (None, "Speedup (base → fixa)")]):
    if met:
        w = 0.36
        b = [base(p, met, "base") for p in PROGS]; f = [base(p, met, "fixa") for p in PROGS]
        ax.bar([i - w / 2 for i in x], b, w - 0.03, color="#b0b0b0", label="base")
        ax.bar([i + w / 2 for i in x], f, w - 0.03, color="#0072B2", label="fixa")
        for i, (bb, ff) in enumerate(zip(b, f)):
            ax.text(i - w / 2, bb, "%.2f" % bb if met == "ipc" else "%.1f" % bb, ha="center", va="bottom", fontsize=8, color=INK)
            ax.text(i + w / 2, ff, "%.2f" % ff if met == "ipc" else "%.1f" % ff, ha="center", va="bottom", fontsize=8, color=INK)
        ax.legend(frameon=False)
    else:
        sp = [base(p, "tempo_ms", "base") / base(p, "tempo_ms", "fixa") for p in PROGS]
        ax.bar(x, sp, 0.55, color=[COR[p] for p in PROGS])
        ax.axhline(1, color=MUTED, lw=1)
        for i, v in enumerate(sp):
            ax.text(i, v, "%.2fx" % v, ha="center", va="bottom", fontsize=9, color=INK)
    ax.set_xticks(list(x)); ax.set_xticklabels([NOMES[p] for p in PROGS]); ax.set_ylabel(lab)
fig.suptitle("Configuração base vs. fixa", x=0.01, ha="left", fontsize=13, fontweight="bold", color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.93)); fig.savefig(os.path.join(out, "campanha_base_vs_fixa.png"), dpi=150); plt.close(fig)

# --- perfil da fixa: mix de uops, misses, erro de preditor
fig, axs = plt.subplots(1, 3, figsize=(15, 4.4))
ax = axs[0]
CM = {"mix_int": ("#0072B2", "inteiro"), "mix_fp": ("#E69F00", "ponto flutuante"), "mix_mem": ("#009E73", "memória")}
bot = [0] * 3
for m, (c, l) in CM.items():
    v = [base(p, m, "fixa") for p in PROGS]
    ax.bar(range(3), v, 0.55, bottom=bot, color=c, label=l, edgecolor="white", linewidth=2)
    for i in range(3):
        if v[i] > 4: ax.text(i, bot[i] + v[i] / 2, "%.0f%%" % v[i], ha="center", va="center", color="white", fontsize=9, fontweight="bold")
    bot = [a + b for a, b in zip(bot, v)]
ax.set_xticks(range(3)); ax.set_xticklabels([NOMES[p] for p in PROGS]); ax.set_ylabel("% dos uops"); ax.legend(frameon=False, loc="lower right", fontsize=8)
ax.set_title("Mix de uops", loc="left", fontsize=10, color=INK)
ax = axs[1]
w = 0.26
for k, (m, l, c) in enumerate([("miss_l1d", "L1D", "#56B4E9"), ("miss_l2", "L2", "#0072B2"), ("miss_l3", "L3", "#003d5c")]):
    v = [base(p, m, "fixa") for p in PROGS]
    ax.bar([i + (k - 1) * w for i in range(3)], v, w - 0.03, color=c, label=l)
ax.set_xticks(range(3)); ax.set_xticklabels([NOMES[p] for p in PROGS]); ax.set_ylabel("miss rate (%)"); ax.legend(frameon=False)
ax.set_title("Miss rate por nível de cache", loc="left", fontsize=10, color=INK)
ax = axs[2]
v = [base(p, "erro_bp_commit", "fixa") for p in PROGS]
mp = [base(p, "mpki", "fixa") for p in PROGS]
ax.bar(range(3), v, 0.55, color=[COR[p] for p in PROGS])
for i, (y, k) in enumerate(zip(v, mp)):
    ax.text(i, y, "%.1f%%\n(%.1f erros/1000 inst)" % (y, k), ha="center", va="bottom", fontsize=8.5, color=INK)
ax.set_ylim(0, max(v) * 1.3)
ax.set_xticks(range(3)); ax.set_xticklabels([NOMES[p] for p in PROGS]); ax.set_ylabel("erro do preditor (% dos desvios comitados)")
ax.set_title("Erro de predição de desvios", loc="left", fontsize=10, color=INK)
fig.suptitle("Perfil dos programas na configuração fixa", x=0.01, ha="left", fontsize=13, fontweight="bold", color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.93)); fig.savefig(os.path.join(out, "campanha_perfil_fixa.png"), dpi=150); plt.close(fig)

# --- resumo: variação relativa de tempo vs. fixa, todos os parâmetros
fig, ax = plt.subplots(figsize=(10, 5))
labels, data = [], {p: [] for p in PROGS}
for param, *_ in PARAMS:
    fx = fixa_nivel(param)
    for n, _ in get(param, "fft", "ipc"):
        if n == fx: continue
        labels.append("%s=%s" % (param, n))
        for p in PROGS:
            t = dict(get(param, p, "tempo_ms"))
            data[p].append((t[n] / t[fx] - 1) * 100)
y = range(len(labels)); h = 0.26
for k, p in enumerate(PROGS):
    ax.barh([i + (k - 1) * h for i in y], data[p], h - 0.03, color=COR[p], label=NOMES[p])
ax.axvline(0, color=MUTED, lw=1)
ax.set_yticks(list(y)); ax.set_yticklabels(labels); ax.invert_yaxis()
ax.set_xlabel("variação do tempo vs. fixa (%)  —  negativo = mais rápido")
ax.legend(frameon=False, loc="lower right")
ax.set_title("Sensibilidade de cada programa a cada parâmetro", loc="left", fontsize=13, fontweight="bold", color=INK)
fig.tight_layout(); fig.savefig(os.path.join(out, "campanha_sensibilidade.png"), dpi=150); plt.close(fig)

# --- versões para os slides: 2 painéis (IPC | tempo), fonte grande, média tracejada
slides = os.path.join(out, "slides")
os.makedirs(slides, exist_ok=True)
with plt.rc_context({"font.size": 15, "axes.titlesize": 16, "legend.fontsize": 13}):
    for param, titulo, xlabel, tipo, _ in PARAMS:
        niveis = [n for n, _ in get(param, "fft", "ipc")]
        rot = [n.replace("BP", "") for n in niveis]
        fx = fixa_nivel(param)
        fig, axs = plt.subplots(1, 2, figsize=(13.3, 5.2))
        x = list(range(len(niveis)))
        for ax, (met, lab) in zip(axs, [("ipc", "IPC"), ("tempo_ms", "Tempo de execução (ms)")]):
            for k, p in enumerate(PROGS):
                ys = [v for _, v in get(param, p, met)]
                if tipo == "linha":
                    ax.plot(x, ys, "-o", color=COR[p], lw=2.5, ms=9, mec="white", mew=1.5, label=NOMES[p])
                else:
                    w = 0.26
                    ax.bar([i + (k - 1) * w for i in x], ys, w - 0.03, color=COR[p], label=NOMES[p])
            if met == "ipc":
                med = [sum(dict(get(param, p, "ipc"))[n] for p in PROGS) / 3 for n in niveis]
                ax.plot(x, med, "--", color=INK, lw=2, marker="_" if tipo == "barra" else None, ms=20, label="média")
            ax.set_xticks(x); ax.set_xticklabels(rot); ax.set_xlabel(xlabel); ax.set_title(lab, loc="left")
            ax.set_ylim(0, ax.get_ylim()[1] * (1.22 if met == "ipc" else 1.05))
            marca_fixa(ax, niveis, fx, bar=(tipo == "barra"))
        axs[0].legend(frameon=False, loc="upper center", ncol=4, columnspacing=1.0, handlelength=1.6)
        fig.tight_layout()
        fig.savefig(os.path.join(slides, "slide_%s.png" % param.replace(".", "_")), dpi=150); plt.close(fig)
print("ok")
