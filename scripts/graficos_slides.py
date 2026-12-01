#!/usr/bin/env python3
"""Gráficos da apresentação (resultados/slides/), lidos direto dos CSVs das simulações.

Cada PNG é desenhado no tamanho exato em que entra no slide (polegadas), então o
tamanho da fonte no gráfico é o tamanho que aparece projetado.
Uso: python3 scripts/graficos_slides.py
"""
import csv, os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import transforms

OUT = "resultados/slides"
os.makedirs(OUT, exist_ok=True)

PROGS = ["fft", "matmul", "ordenacao"]
NOME = {"fft": "FFT", "matmul": "matmul", "ordenacao": "ordenação"}
COR = {"fft": "#0072B2", "matmul": "#D55E00", "ordenacao": "#009E73", "media": "#4B5563"}
MARK = {"fft": "o", "matmul": "s", "ordenacao": "^", "media": "D"}
INK, MUTED, GRID, BAND = "#1F2937", "#6B7280", "#E5E7EB", "#EEF0F3"
DPI = 300

plt.rcParams.update({
    "font.family": "Liberation Sans", "font.size": 11,
    "axes.edgecolor": "#9CA3AF", "axes.labelcolor": INK, "axes.linewidth": 0.8,
    "xtick.color": INK, "ytick.color": INK, "xtick.labelsize": 11, "ytick.labelsize": 10,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.axisbelow": True, "savefig.dpi": DPI, "savefig.facecolor": "white",
})


def br(x, d=2):
    return f"{x:.{d}f}".replace(".", ",")


def pct(x, d=1):
    s = f"{x:+.{d}f}".replace(".", ",")
    return s.replace("-", "−") + "%"


def ler(path):
    rows = list(csv.DictReader(open(path)))
    for r in rows:
        for k in ("tempo_ms", "ipc", "insts_M", "miss_l1d", "erro_bp_commit", "mpki", "busca_por_commit"):
            r[k] = float(r[k])
    return rows


CAMP = ler("resultados/campanha/tabela.csv")


def serie(rows, param, prog, metric):
    return [r[metric] for r in rows if r["parametro"] == param and r["programa"] == prog]


def niveis(rows, param, prog="fft"):
    return [r["nivel"] for r in rows if r["parametro"] == param and r["programa"] == prog]


def novo(w, h):
    fig = plt.figure(figsize=(w, h))
    return fig


def titulo(ax, txt, pad=20):
    ax.set_title(txt, loc="left", fontsize=12, fontweight="bold", color=INK, pad=pad)


def faixa_fixa(ax, i, ytxt=True):
    ax.axvspan(i - 0.38, i + 0.38, color=BAND, zorder=0, lw=0)
    if ytxt:
        ax.text(i, 1.0, "fixa", transform=transforms.blended_transform_factory(ax.transData, ax.transAxes),
                ha="center", va="bottom", fontsize=9.5, color=MUTED, fontweight="bold")


def nomes_finais(ax, xs, ys_por_serie, sep_pt=13):
    """Nome de cada série à direita do último ponto, empurrando para não sobrepor."""
    fig = ax.figure
    to_pt = 72.0 / fig.dpi
    itens = []
    for key, ys in ys_por_serie.items():
        disp = ax.transData.transform((xs[-1], ys[-1]))
        itens.append([disp[1] * to_pt, key, ys[-1]])
    itens.sort(key=lambda t: t[0])
    for _ in range(50):
        moved = False
        for a, b in zip(itens, itens[1:]):
            if b[0] - a[0] < sep_pt:
                d = (sep_pt - (b[0] - a[0])) / 2
                a[0] -= d; b[0] += d; moved = True
        if not moved:
            break
    inv = ax.transData.inverted()
    for ypt, key, _ in itens:
        x_disp = ax.transData.transform((xs[-1], 0))[0]
        _, ydata = inv.transform((x_disp, ypt / to_pt))
        ax.annotate(NOME.get(key, key), xy=(xs[-1], ydata), xytext=(14, 0), textcoords="offset points",
                    va="center", ha="left", fontsize=10.5, fontweight="bold",
                    color=COR.get(key, MUTED), annotation_clip=False)


POS = {"a": ((0, 7), "center", "bottom"), "b": ((0, -8), "center", "top"),
       "l": ((-8, 0), "right", "center"), "r": ((8, 0), "left", "center"),
       "L": ((-6, 6), "right", "bottom"), "R": ((6, 6), "left", "bottom")}


def rotulo(ax, x, y, txt, c, cor, fs=9.5):
    if c == "n":
        return
    off, ha, va = POS[c]
    ax.annotate(txt, (x, y), xytext=off, textcoords="offset points", ha=ha, va=va, fontsize=fs,
                color=cor, fontweight="bold", zorder=5,
                bbox=dict(boxstyle="square,pad=0.08", fc="white", ec="none", alpha=0.85))


def linhas(fname, w, h, labels, series, ylabel_title, ylim, fmt, fixa_idx, pos=None,
           media=None, yfmt=None, nomes=True, xlabel=None, right=0.80, anot=None):
    """series: {prog: [valores]}; pos: {prog: 'aaab..'} posição do rótulo (a=acima, b=abaixo, n=nenhum)."""
    fig = novo(w, h)
    bot = (0.62 if xlabel else 0.34) / h
    ax = fig.add_axes([0.11, bot, right - 0.11, 1 - bot - 0.62 / h])
    xs = list(range(len(labels)))
    if fixa_idx is not None:
        faixa_fixa(ax, fixa_idx)
    allv = {}
    if media is not None:
        ax.plot(xs, media, color=COR["media"], ls=(0, (4, 3)), lw=1.6, zorder=2)
        allv["média"] = media
        COR["média"] = COR["media"]
    for p, ys in series.items():
        ax.plot(xs, ys, color=COR[p], lw=2.2, marker=MARK[p], ms=6.5, mec="white", mew=1.0, zorder=3)
        allv[p] = ys
        pp = (pos or {}).get(p, "a" * len(ys))
        for x, y, c in zip(xs, ys, pp):
            rotulo(ax, x, y, fmt(y), c, COR[p])
    ax.set_xticks(xs)
    ax.set_xticklabels(labels)
    ax.set_xlim(-0.45, len(xs) - 0.55)
    ax.set_ylim(*ylim)
    if yfmt is None:
        yfmt = lambda v: br(v, 1)
    if yfmt:
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: yfmt(v)))
    ax.tick_params(axis="x", length=0, pad=6)
    ax.tick_params(axis="y", length=0)
    if xlabel:
        ax.set_xlabel(xlabel, fontsize=10, color=MUTED)
    titulo(ax, ylabel_title)
    if nomes:
        nomes_finais(ax, xs, allv)
    for x, y, txt, cor in (anot or []):
        ax.text(x, y, txt, ha="right", va="center", fontsize=10.5, fontweight="bold", color=cor)
    fig.savefig(os.path.join(OUT, fname))
    plt.close(fig)


def media_ipc(rows, param):
    s = [serie(rows, param, p, "ipc") for p in PROGS]
    return [sum(v) / 3 for v in zip(*s)]


def eixo_y(ax, d=1):
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: br(v, d)))


def legenda(fig, x, y, itens, fs=9.5):
    """Legenda manual em linha: itens = [(texto, cor)]."""
    for txt, cor in itens:
        t = fig.text(x, y, "■ " + txt, color=cor, fontsize=fs, fontweight="bold", va="center")
        fig.canvas.draw()
        bb = t.get_window_extent().transformed(fig.transFigure.inverted())
        x = bb.x1 + 0.03


def salvar(fig, nome):
    fig.savefig(os.path.join(OUT, nome))
    plt.close(fig)


W, H = 4.45, 3.25        # gráficos de IPC e tempo
WS, HS = 4.45, 2.45      # gráficos de apoio
bw = 0.26

# ---------------------------------------------------------------- parâmetro 1: largura
lv = niveis(CAMP, "width")
ipc = {p: serie(CAMP, "width", p, "ipc") for p in PROGS}
tms = {p: serie(CAMP, "width", p, "tempo_ms") for p in PROGS}
fx = lv.index("4")
linhas("p1_ipc.png", W, H, lv, ipc, "IPC", (0.55, 1.36), lambda v: br(v), fx,
       pos={"fft": "aaaaa", "matmul": "bbbbb", "ordenacao": "aaaaa"}, media=media_ipc(CAMP, "width"),
       xlabel="largura (instruções por ciclo)")
linhas("p1_tempo.png", W, H, lv, tms, "Tempo de execução (ms)", (9.0, 22.5), lambda v: br(v, 1), fx,
       pos={"fft": "bbbbb", "matmul": "aaaaa", "ordenacao": "aaaaa"},
       xlabel="largura (instruções por ciclo)", yfmt=lambda v: br(v, 0))

busca = {p: serie(CAMP, "width", p, "busca_por_commit") for p in PROGS}
linhas("p1_busca.png", WS, HS, lv, busca, "Instruções buscadas por instrução comitada", (0.5, 3.3),
       lambda v: br(v), fx, pos={"fft": "nnnna", "matmul": "nnnnn", "ordenacao": "aaaaa"},
       yfmt=lambda v: br(v, 0))

FU = ler("resultados/var_largura_fu/tabela.csv")
def fu(param, nivel, prog):
    return [r["ipc"] for r in FU if r["parametro"] == param and r["nivel"] == nivel and r["programa"] == prog][0]
cfgs = [("fixa\n(2 ALU, 1 Mem)", "IntALU.count", "2"), ("3 ALU", "IntALU.count", "3"),
        ("4 ALU\n+2 Mem", "IntALU.count+Mem.count", "4+2"),
        ("4 ALU+2 Mem\n+192 regs", "IntALU.count+Mem.count+numPhysIntRegs", "4+2+192"),
        ("largura 8\n+4 ALU+2 Mem", "width+IntALU.count+Mem.count", "8+4+2")]
fig = novo(WS, HS)
ax = fig.add_axes([0.08, 0.25, 0.90, 0.53])
for k, p in enumerate(PROGS):
    vals = [fu(pa, nv, p) for _, pa, nv in cfgs]
    xs = [i + (k - 1) * bw for i in range(len(cfgs))]
    ax.bar(xs, vals, bw * 0.92, color=COR[p], zorder=3)
    for x, v in zip(xs, vals):
        ax.text(x, v + 0.03, br(v), ha="center", va="bottom", fontsize=7.5, color=COR[p],
                fontweight="bold", rotation=90)
ax.set_xticks(range(len(cfgs)))
ax.set_xticklabels([c[0] for c in cfgs], fontsize=8.5)
ax.set_ylim(0, 1.95); ax.set_yticks([0, 0.5, 1.0, 1.5])
ax.tick_params(length=0)
eixo_y(ax)
fig.text(0.015, 0.975, "IPC com mais recursos de execução", fontsize=12, fontweight="bold", color=INK, va="top")
legenda(fig, 0.015, 0.855, [(NOME[p], COR[p]) for p in PROGS], fs=9)
salvar(fig, "p1_unidades.png")

# ---------------------------------------------------------------- parâmetro 2: preditor
lv = niveis(CAMP, "branchPred")
lab = ["Local", "BiMode", "Tournament", "LTAGE"]
ipc = {p: serie(CAMP, "branchPred", p, "ipc") for p in PROGS}
tms = {p: serie(CAMP, "branchPred", p, "tempo_ms") for p in PROGS}
fx = lv.index("TournamentBP")
# IPC com o eixo Y quebrado: FFT/matmul/média em cima, ordenação embaixo, MESMA escala nas duas faixas
def ipc_quebrado(fname, labels, series, media, fixa_idx, cima, baixo, ganho_txt):
    fig = novo(W, H)
    alt = {"c": cima[1] - cima[0], "b": baixo[1] - baixo[0]}
    bot, top, gap = 0.62 / H, 1 - 0.62 / H, 0.035
    tot = top - bot - gap
    hb = tot * alt["b"] / (alt["c"] + alt["b"]); hc = tot - hb
    axc = fig.add_axes([0.11, bot + hb + gap, 0.69, hc])
    axb = fig.add_axes([0.11, bot, 0.69, hb], sharex=axc)
    xs = list(range(len(labels)))
    for ax, (lo, hi) in ((axc, cima), (axb, baixo)):
        faixa_fixa(ax, fixa_idx, ytxt=(ax is axc))
        ax.set_ylim(lo, hi)
        ax.tick_params(axis="y", length=0); ax.tick_params(axis="x", length=0, pad=6)
        ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(0.1))
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: br(v, 1)))
    axc.spines["bottom"].set_visible(False)
    plt.setp(axc.get_xticklabels(), visible=False)
    axc.tick_params(axis="x", length=0)
    # marcas de quebra no eixo Y
    for ax, y in ((axc, 0), (axb, 1)):
        ax.plot([-0.015, 0.015], [y - 0.03, y + 0.03], transform=ax.transAxes, color="#9CA3AF", lw=1.2, clip_on=False)
    axc.plot(xs, media, color=COR["media"], ls=(0, (4, 3)), lw=1.6, zorder=2)
    posc = {"fft": "aaaa", "matmul": "bbbb"}
    for p in ("fft", "matmul"):
        axc.plot(xs, series[p], color=COR[p], lw=2.2, marker=MARK[p], ms=6.5, mec="white", mew=1.0, zorder=3)
        for x, y, c in zip(xs, series[p], posc[p]):
            rotulo(axc, x, y, br(y), c, COR[p])
    o = series["ordenacao"]
    axb.plot(xs, o, color=COR["ordenacao"], lw=2.6, marker=MARK["ordenacao"], ms=7.5, mec="white", mew=1.0, zorder=3)
    for x, y in zip(xs, o):
        rotulo(axb, x, y, br(y), "a" if x < len(xs) - 1 else "l", COR["ordenacao"])
    axb.annotate(ganho_txt, xy=(len(xs) - 1, o[-1]), xytext=(len(xs) - 1.05, baixo[0] + 0.02),
                 ha="right", va="bottom", fontsize=10.5, fontweight="bold", color=COR["ordenacao"])
    axb.set_xticks(xs); axb.set_xticklabels(labels)
    axb.set_xlim(-0.45, len(xs) - 0.55)
    axb.set_xlabel("preditor de desvios", fontsize=10, color=MUTED)
    titulo(axc, "IPC")
    COR["média"] = COR["media"]
    nomes_finais(axc, xs, {"fft": series["fft"], "matmul": series["matmul"], "média": media})
    nomes_finais(axb, xs, {"ordenacao": o})
    salvar(fig, fname)


ipc_quebrado("p2_ipc.png", lab, ipc, media_ipc(CAMP, "branchPred"), fx, (0.98, 1.31), (0.62, 0.95),
             pct((ipc["ordenacao"][-1] / ipc["ordenacao"][0] - 1) * 100, 0) + " do Local\nao LTAGE")
linhas("p2_tempo.png", W, H, lab, tms, "Tempo de execução (ms)", (9.5, 21.0), lambda v: br(v, 1), fx,
       pos={"fft": "bbbb", "matmul": "aaaa", "ordenacao": "aaal"}, xlabel="preditor de desvios",
       yfmt=lambda v: br(v, 0),
       anot=[(2.95, 19.6, pct((tms["ordenacao"][-1] / tms["ordenacao"][0] - 1) * 100, 0) + " do Local ao LTAGE",
              COR["ordenacao"])])

erro = {p: serie(CAMP, "branchPred", p, "erro_bp_commit") for p in PROGS}
fig = novo(WS, HS)
ax = fig.add_axes([0.08, 0.13, 0.90, 0.65])
for k, p in enumerate(PROGS):
    xs = [i + (k - 1) * bw for i in range(4)]
    ax.bar(xs, erro[p], bw * 0.92, color=COR[p], zorder=3)
    for x, v in zip(xs, erro[p]):
        ax.text(x, v + 0.4, br(v, 1) if v >= 1 else br(v, 2), ha="center", va="bottom", fontsize=8,
                color=COR[p], fontweight="bold")
ax.set_xticks(range(4)); ax.set_xticklabels(["Local", "BiMode", "Tournament (fixa)", "LTAGE"], fontsize=9.5)
ax.get_xticklabels()[fx].set_fontweight("bold")
ax.set_xlim(-0.5, 3.5); ax.set_ylim(0, 22)
ax.tick_params(length=0)
eixo_y(ax, 0)
fig.text(0.015, 0.975, "Erro do preditor (% dos desvios comitados)", fontsize=12, fontweight="bold", color=INK, va="top")
legenda(fig, 0.015, 0.855, [(NOME[p], COR[p]) for p in PROGS], fs=9)
salvar(fig, "p2_erro.png")

ORD = ler("resultados/var_ordenacao/tabela.csv")
com = [[r["tempo_ms"] for r in ORD if r["nivel"] == n and r["programa"] == "ordenacao"][0] for n in lv]
sem = [[r["tempo_ms"] for r in ORD if r["nivel"] == n and r["programa"] == "ordenacao_sd"][0] for n in lv]
fig = novo(WS, HS)
ax = fig.add_axes([0.31, 0.17, 0.66, 0.60])
ax.grid(axis="x", color=GRID); ax.grid(axis="y", visible=False)
ys = list(range(4))[::-1]
for y, a, b in zip(ys, com, sem):
    ax.plot([b, a], [y, y], color="#C9CED6", lw=3, zorder=1, solid_capstyle="round")
    ax.plot(a, y, "o", color=COR["ordenacao"], ms=9, zorder=3, mec="white")
    ax.plot(b, y, "o", color=INK, ms=9, zorder=3, mec="white")
    for v, cor in ((a, COR["ordenacao"]), (b, INK)):
        dir_ = 1 if v == max(a, b) else -1
        ax.text(v + 0.15 * dir_, y, br(v, 1), va="center", ha="left" if dir_ > 0 else "right", fontsize=9.5,
                color=cor, fontweight="bold")
ax.set_yticks(ys)
ax.set_yticklabels(["Local", "BiMode", "Tournament (fixa)", "LTAGE"], fontsize=9.5)
ax.get_yticklabels()[fx].set_fontweight("bold")
lo, hi = min(com + sem), max(com + sem)
ax.set_xlim(lo - 1.0, hi + 1.0); ax.set_ylim(-0.6, 3.6)
ax.tick_params(length=0)
ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: br(v, 0)))
ax.set_xlabel("tempo da ordenação (ms)", fontsize=9.5, color=MUTED)
fig.text(0.02, 0.965, "Ordenação: partição com if (v[j] < pivô) vs. sem desvio (branchless)", fontsize=12, fontweight="bold",
         color=INK, va="top")
legenda(fig, 0.02, 0.84, [("com desvio (if)", COR["ordenacao"]), ("sem desvio (setl, +14% instruções)", INK)], fs=9)
salvar(fig, "p2_semdesvio.png")

# ---------------------------------------------------------------- parâmetro 3: L1D
lv = niveis(CAMP, "L1D.size")
lab = [n.replace("kB", "") for n in lv]
ipc = {p: serie(CAMP, "L1D.size", p, "ipc") for p in PROGS}
tms = {p: serie(CAMP, "L1D.size", p, "tempo_ms") for p in PROGS}
fx = lv.index("32kB")
linhas("p3_ipc.png", W, H, lab, ipc, "IPC", (0.45, 2.15), lambda v: br(v), fx,
       pos={"fft": "aaaaLa", "matmul": "aaabbb", "ordenacao": "bbbbbb"}, media=media_ipc(CAMP, "L1D.size"),
       xlabel="tamanho da L1D (kB)", yfmt=lambda v: br(v, 2))
linhas("p3_tempo.png", W, H, lab, tms, "Tempo de execução (ms)", (5.0, 22.5), lambda v: br(v, 1), fx,
       pos={"fft": "bbbbbb", "matmul": "aaaaaa", "ordenacao": "bbbaaa"}, xlabel="tamanho da L1D (kB)",
       yfmt=lambda v: br(v, 0))

miss = {p: serie(CAMP, "L1D.size", p, "miss_l1d") for p in PROGS}
linhas("p3_miss.png", WS, HS, lab, miss, "Taxa de miss da L1D (%)", (-9, 68), lambda v: br(v, 0), fx,
       pos={"fft": "aaaaaa", "matmul": "aaabnn", "ordenacao": "bnnnnn"}, yfmt=lambda v: br(v, 0))

MM = ler("resultados/var_matmul/tabela.csv")
lvm = ["4kB", "8kB", "16kB", "32kB", "64kB"]
VERS = [("matmul", "ijk (original)", "#D55E00", "o", "-", "nnrbn"),
        ("matmul_pad", "ijk + padding", "#7A3300", "s", "--", "nabnn"),
        ("matmul_ikj", "ikj", "#4B5563", "^", "-", "nnnnn"),
        ("matmul_blk", "blocada", "#7B6BB0", "D", "-", "nnnnn")]
fig = novo(WS, HS)
ax = fig.add_axes([0.08, 0.20, 0.62, 0.57])
faixa_fixa(ax, 3)
xs = list(range(len(lvm)))
fin = []
for prog, nome, cor, mk, ls, pp in VERS:
    ys = [[r["tempo_ms"] for r in MM if r["nivel"] == n and r["programa"] == prog][0] for n in lvm]
    ax.plot(xs, ys, color=cor, marker=mk, ms=6, lw=2, ls=ls, mec="white", zorder=3)
    fin.append((ys[-1], nome, cor))
    for x, y, c in zip(xs, ys, pp):
        rotulo(ax, x, y, br(y, 1), c, cor, fs=9)
ax.set_xticks(xs); ax.set_xticklabels([n.replace("kB", "") for n in lvm])
ax.set_xlim(-0.45, len(xs) - 0.55); ax.set_ylim(11, 20.5)
ax.tick_params(length=0)
eixo_y(ax, 0)
ax.set_xlabel("tamanho da L1D (kB)", fontsize=9.5, color=MUTED)
titulo(ax, "Matmul: tempo (ms) de 4 versões do código")
fin.sort()
for (yv, nome, cor), yp in zip(fin, [12.6, 14.8, 16.6, 18.0]):
    ax.annotate(nome, xy=(4, yv), xytext=(4.4, yp), textcoords="data", va="center", ha="left",
                fontsize=9.5, fontweight="bold", color=cor, annotation_clip=False)
salvar(fig, "p3_versoes.png")

# ---------------------------------------------------------------- média do IPC (faixa larga no slide 10)
fig = novo(9.1, 1.95)
specs = [("width", ["2", "3", "4", "6", "8"], "4", "Largura (instr./ciclo)"),
         ("branchPred", ["Local", "BiMode", "Tournament", "LTAGE"], "TournamentBP", "Preditor"),
         ("L1D.size", ["4", "8", "16", "32", "64", "128"], "32kB", "L1D (kB)")]
larg = [5, 5.9, 6]
x0, gap = 0.045, 0.04
tot = 1 - x0 - 0.005 - gap * 2
for (param, labs, fxn, nome), n in zip(specs, larg):
    k = len(labs)
    wfrac = tot * n / sum(larg)
    ax = fig.add_axes([x0, 0.14, wfrac, 0.58])
    x0 += wfrac + gap
    m = media_ipc(CAMP, param)
    lvp = niveis(CAMP, param)
    ref = m[lvp.index(fxn)]
    cores = [INK if l == fxn else "#AEB6C2" for l in lvp]
    ax.bar(range(k), m, 0.66, color=cores, zorder=3)
    for i, v in enumerate(m):
        t = br(v) if lvp[i] == fxn else br(v) + "  " + pct((v / ref - 1) * 100)
        ax.text(i, v + 0.03, br(v), ha="center", va="bottom", fontsize=9, color=INK, fontweight="bold")
        if lvp[i] != fxn:
            d = (v / ref - 1) * 100
            ax.text(i, v / 2, pct(d), ha="center", va="center", fontsize=8.5, color=INK, fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.9))
        else:
            ax.text(i, v / 2, "fixa", ha="center", va="center", fontsize=8.5, color="white", fontweight="bold")
    ax.set_xticks(range(k)); ax.set_xticklabels(labs, fontsize=9)
    ax.set_ylim(0, 1.42); ax.set_yticks([0, 0.5, 1.0])
    eixo_y(ax)
    if param != "width":
        ax.set_yticklabels([])
    ax.tick_params(length=0, pad=3)
    ax.set_title(nome, loc="left", fontsize=10.5, fontweight="bold", color=MUTED, pad=4)
fig.text(0.005, 0.97, "IPC médio dos 3 programas em cada nível (% = diferença para a fixa)", fontsize=12,
         fontweight="bold", color=INK, va="top")
salvar(fig, "media_ipc.png")

# ganho no IPC médio a cada dobra
mw = dict(zip(niveis(CAMP, "width"), media_ipc(CAMP, "width")))
ml = dict(zip(niveis(CAMP, "L1D.size"), media_ipc(CAMP, "L1D.size")))
LAT = ler("resultados/var_l1d_latencia/tabela.csv")
def mlat(nivel):
    v = [r["ipc"] for r in LAT if r["nivel"] == nivel]
    return sum(v) / len(v)
dobras = [("Largura 2 → 4", mw["4"] / mw["2"] - 1, "d"),
          ("Largura 4 → 8", mw["8"] / mw["4"] - 1, "d"),
          ("L1D 4 → 8 → 16 kB", ml["16kB"] / ml["4kB"] - 1, "d"),
          ("L1D 16 → 32 kB", ml["32kB"] / ml["16kB"] - 1, "d"),
          ("L1D 32 → 64 kB", ml["64kB"] / ml["32kB"] - 1, "d"),
          ("    com +1 ciclo", mlat("64kB+3") / ml["32kB"] - 1, "r"),
          ("L1D 64 → 128 kB", ml["128kB"] / ml["64kB"] - 1, "d"),
          ("    com +1 ciclo", mlat("128kB+4") / mlat("64kB+3") - 1, "r")]
fig = novo(4.45, 1.85)
ax = fig.add_axes([0.33, 0.02, 0.55, 0.80])
ax.grid(False)
ys = list(range(len(dobras)))[::-1]
for y, (nome, g, t) in zip(ys, dobras):
    cor = "#374151" if t == "d" else "#A5ADBA"
    ax.barh(y, g * 100, 0.68, color=cor, zorder=3)
    ax.text(max(g * 100, 0) + 0.4, y, pct(g * 100), va="center", ha="left", fontsize=9, color=INK,
            fontweight="bold")
ax.set_yticks(ys)
ax.set_yticklabels([d[0] for d in dobras], fontsize=9)
for tl, d in zip(ax.get_yticklabels(), dobras):
    if d[2] == "r":
        tl.set_color(MUTED)
ax.set_xlim(0, 21); ax.set_xticks([])
ax.spines["bottom"].set_visible(False)
ax.tick_params(length=0)
ax.axhline(ys[1] - 0.5, color="#D1D5DB", lw=1)
fig.text(0.005, 0.985, "Ganho no IPC médio a cada dobra", fontsize=12, fontweight="bold", color=INK, va="top")
salvar(fig, "dobra.png")

# ---------------------------------------------------------------- base × fixa
fig = novo(3.4, 2.75)
ax = fig.add_axes([0.11, 0.11, 0.87, 0.66])
bb = [[r["ipc"] for r in CAMP if r["config"] == "base" and r["programa"] == p][0] for p in PROGS]
ff = [[r["ipc"] for r in CAMP if r["config"] == "fixa" and r["parametro"] == "fixa" and r["programa"] == p][0] for p in PROGS]
for i, (a, b, p) in enumerate(zip(bb, ff, PROGS)):
    ax.bar(i - 0.19, a, 0.36, color="#C9CED6", zorder=3)
    ax.bar(i + 0.19, b, 0.36, color=COR[p], zorder=3)
    ax.text(i - 0.19, a + 0.03, br(a), ha="center", va="bottom", fontsize=9, color=MUTED, fontweight="bold")
    ax.text(i + 0.19, b + 0.03, br(b), ha="center", va="bottom", fontsize=9, color=COR[p], fontweight="bold")
    ax.text(i, 1.50, pct((b / a - 1) * 100, 0), ha="center", va="center", fontsize=11, color=INK, fontweight="bold")
ax.set_xticks(range(3)); ax.set_xticklabels([NOME[p] for p in PROGS])
ax.set_ylim(0, 1.62); ax.set_yticks([0, 0.5, 1.0])
eixo_y(ax)
ax.tick_params(length=0)
fig.text(0.02, 0.975, "IPC: base (cinza) × fixa", fontsize=12, fontweight="bold", color=INK, va="top")
fig.text(0.02, 0.875, "ganho de IPC da fixa sobre a base", fontsize=9, color=MUTED, va="top")
salvar(fig, "base_fixa.png")

print("gráficos em", OUT)
