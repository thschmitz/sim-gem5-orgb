#!/usr/bin/env python3
"""Gráficos dos experimentos de confirmação (E1–E4), lidos de resultados/var_*/tabela.csv
e de resultados/campanha/tabela.csv. Uso: graficos_experimentos.py [dir_resultados]"""
import csv, os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

RES = sys.argv[1] if len(sys.argv) > 1 else "resultados"
INK, MUTED, GRID = "#222222", "#666666", "#e3e3e3"
COR = {"fft": "#0072B2", "matmul": "#E69F00", "ordenacao": "#009E73"}
NOMES = {"fft": "FFT", "matmul": "matmul", "ordenacao": "ordenação"}
PROGS = ["fft", "matmul", "ordenacao"]
plt.rcParams.update({"font.size": 12, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
    "xtick.color": INK, "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True})
TXT = ("parametro", "nivel", "config", "programa", "saida_confere", "fu_top")


def tabela(nome):
    rows = list(csv.DictReader(open(os.path.join(RES, nome, "tabela.csv"))))
    for r in rows:
        for k in r:
            if k not in TXT:
                try: r[k] = float(r[k])
                except ValueError: r[k] = float("nan")
    return rows


def val(rows, cfg, prog, met):
    v = [r[met] for r in rows if r["config"] == cfg and r["programa"] == prog]
    if not v:
        raise KeyError("%s / %s não está na tabela" % (cfg, prog))
    return v[0]


def save(fig, nome):
    fig.savefig(os.path.join(RES, nome), dpi=150, bbox_inches="tight"); plt.close(fig)
    print(nome)


def titulo(fig, t, y=1.02):
    fig.suptitle(t, x=0.01, y=y, ha="left", fontsize=14, fontweight="bold", color=INK)


camp = tabela("campanha")

# ---------------------------------------------------------------- E1: matmul × L1D
t = tabela("var_matmul")
tams = ["4kB", "8kB", "16kB", "32kB", "64kB"]
cfgs = ["fixa" if n == "32kB" else "fixa__L1D.size-" + n for n in tams]
VAR = [("matmul", "ijk (original)", "#E69F00", "-o"), ("matmul_pad", "ijk + 1 int de padding por linha", "#8a5a00", "--s"),
       ("matmul_ikj", "ikj (B por linha)", "#56B4E9", "-^"), ("matmul_blk", "blocada (BS = 32)", "#0072B2", "-D")]
fig, axs = plt.subplots(1, 2, figsize=(14, 4.8))
for prog, nome, cor, est in VAR:
    insts = val(t, "fixa", prog, "insts_M")
    axs[0].plot(range(5), [val(t, c, prog, "miss_l1d") for c in cfgs], est, color=cor, lw=2.2, ms=8, mec="white", label=nome)
    axs[1].plot(range(5), [val(t, c, prog, "tempo_ms") for c in cfgs], est, color=cor, lw=2.2, ms=8, mec="white",
                label="%s — %.1f M inst" % (nome.split(" (")[0], insts))
for ax, lab in zip(axs, ["miss rate da L1D (%)", "tempo de execução (ms)"]):
    ax.set_xticks(range(5)); ax.set_xticklabels([n.replace("kB", " kB") for n in tams]); ax.set_xlabel("tamanho da L1D")
    ax.set_title(lab, loc="left", fontsize=12); ax.set_ylim(bottom=0); ax.axvline(3, color=MUTED, ls=":", lw=1)
axs[0].set_ylim(0, 88)
axs[0].legend(frameon=False, fontsize=10, loc="upper right", ncol=2)
axs[1].legend(frameon=False, fontsize=10, loc="lower left")
titulo(fig, "E1 — matmul: o degrau da L1D é conflito de conjuntos (o padding move o degrau)")
save(fig, "exp_e1_matmul_l1d.png")

# ---------------------------------------------------------------- E2: ordenação com/sem desvio × preditor
t = tabela("var_ordenacao")
PRED = ["LocalBP", "BiModeBP", "TournamentBP", "LTAGE"]
cfgp = ["fixa" if p == "TournamentBP" else "fixa__branchPred-" + p for p in PRED]
fig, axs = plt.subplots(1, 3, figsize=(16, 4.6))
w = 0.38
for k, (prog, nome, cor) in enumerate([("ordenacao", "com desvio (if)", COR["ordenacao"]), ("ordenacao_sd", "sem desvio (setl)", "#7a7a7a")]):
    for ax, met, fmt in zip(axs, ["tempo_ms", "mpki", "ipc"], ["%.1f", "%.1f", "%.2f"]):
        ys = [val(t, c, prog, met) for c in cfgp]
        xs = [i + (k - 0.5) * w for i in range(4)]
        ax.bar(xs, ys, w - 0.04, color=cor, label=nome)
        for x, y in zip(xs, ys):
            ax.text(x, y, fmt % y, ha="center", va="bottom", fontsize=9)
for ax, lab in zip(axs, ["tempo de execução (ms)", "erros do preditor por 1000 instruções", "IPC"]):
    ax.set_xticks(range(4)); ax.set_xticklabels([p.replace("BP", "") for p in PRED]); ax.set_title(lab, loc="left", fontsize=12)
    ax.get_xticklabels()[2].set_fontweight("bold")
axs[0].set_ylim(0, axs[0].get_ylim()[1] * 1.22)
axs[0].legend(frameon=False, fontsize=10, loc="upper center", ncol=2)
titulo(fig, "E2 — ordenação: tirar o desvio no software × trocar o preditor no hardware")
save(fig, "exp_e2_ordenacao_semdesvio.png")

# ---------------------------------------------------------------- E3: unidades funcionais × largura
t = tabela("var_largura_fu")
CF = [("fixa", "fixa\n(larg. 4, 2 ALU, 1 Mem)", t),
      ("fixa__IntALU.count-3", "3 ALU", t),
      ("fixa__IntALU.count-4", "4 ALU", t),
      ("fixa__IntALU.count_Mem.count-4_2", "4 ALU\n2 Mem", t),
      ("fixa__IntALU.count_Mem.count_numPhysIntRegs-4_2_192", "4 ALU, 2 Mem\n192 regs int", t),
      ("fixa__width-8", "largura 8\n(2 ALU, 1 Mem)", camp),
      ("fixa__width_IntALU.count_Mem.count-8_4_2", "largura 8\n4 ALU, 2 Mem", t)]
fig, ax = plt.subplots(figsize=(15, 4.8))
w = 0.26
for k, p in enumerate(PROGS):
    ys = [val(tb, c, p, "ipc") for c, _, tb in CF]
    xs = [i + (k - 1) * w for i in range(len(CF))]
    ax.bar(xs, ys, w - 0.03, color=COR[p], label=NOMES[p])
    for x, y in zip(xs, ys):
        ax.text(x, y, "%.2f" % y, ha="center", va="bottom", fontsize=8.5)
ax.set_xticks(range(len(CF))); ax.set_xticklabels([n for _, n, _ in CF], fontsize=10); ax.set_ylabel("IPC")
ax.axvline(4.5, color=MUTED, ls=":", lw=1); ax.set_ylim(0, ax.get_ylim()[1] * 1.08)
ax.legend(frameon=False, ncol=3, loc="upper left")
titulo(fig, "E3 — mais unidades funcionais: o que destrava a largura")
save(fig, "exp_e3_unidades_funcionais.png")
