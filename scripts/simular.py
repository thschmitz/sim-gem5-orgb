#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Automatiza as simulações do Trabalho 2: monta as configurações, roda o gem5 em
paralelo, confere a saída dos programas e gera as tabelas de comparação.

Use pelo atalho scripts/simular.sh. Exemplos em: scripts/simular.sh --help
"""

import argparse
import concurrent.futures
import hashlib
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIGS = os.path.join(RAIZ, 'configs')
RESULTADOS = os.path.join(RAIZ, 'resultados')
GEM5 = os.environ.get('GEM5', os.path.expanduser('~/gem5/gem5'))
MARCA = '.gerado_por_simular'   # arquivo que identifica as pastas criadas por este script
NAN = float('nan')

AJUDA = """
modos:
  diagnostico   roda a configuração de partida (base, ou fixa com --de fixa) e mostra
                os gargalos de cada programa, com sugestões de parâmetros para testar.
  explorar      a partir da base (ou --de fixa), testa cada mudança passada com -p, uma
                de cada vez, e ranqueia pelo ganho médio. Serve para escolher a fixa.
  campanha      a campanha do enunciado: monta a fixa a partir de configs/fixa.txt, roda
                base, fixa e cada nível dos parâmetros -p, e gera as tabelas por parâmetro.

parâmetros (-p "CHAVE=v1,v2,v3"):
  CHAVE pode ser:
    atributo da CPU      numROBEntries, numIQEntries, SQEntries, numPhysFloatRegs,
                         branchPred, fetchToDecodeDelay ...  (classe MyO3CPU)
    width                as 7 larguras do pipeline de uma vez (máximo 8)
    Classe.atributo      com os apelidos L1I, L1D, L2, L3, IntALU, IntMultDiv, FPALU,
                         FPMultDiv, SIMD, Mem (ou o nome da classe, ex.: BasicL2Cache)
    L1D.data_latency     latência de dados da L1D (o script edita o system_manager.py)
    clock                frequência (base_system.py), ex.: clock=1GHz,2GHz,3GHz
  Tamanhos e frequências podem ir sem aspas (256kB, 2GHz). Preditores sem "()" (LTAGE).
  Várias mudanças no mesmo nível: separe as chaves e os valores com "+", na mesma ordem:
    -p "IntALU.count+Mem.count=4+2"   -p "L1D.size+L1D.data_latency=64kB+3,128kB+4"

exemplos:
  scripts/simular.sh diagnostico
  scripts/simular.sh explorar -p "numPhysFloatRegs=128,192" -p "SQEntries=24,32" -p "SIMD.count=2"
  scripts/simular.sh campanha -p "SIMD.count=1,2,3,4" -p "L2.size=128kB,256kB,512kB,1MB" \\
                              -p "branchPred=LocalBP,BiModeBP,TournamentBP,LTAGE"

Simulações já feitas com a mesma configuração, o mesmo executável e os mesmos
argumentos são reaproveitadas: rodar de novo só simula o que mudou.
Saída: resultados/<modo>/relatorio.md, tabela.csv e parametro<N>.csv
(ou resultados/<pasta>/ com --saida <pasta>, para não sobrescrever um relatório anterior).
"""


class ErroUso(Exception):
    pass


def aviso(msg):
    print('AVISO: ' + msg, file=sys.stderr)


# =====================================================================
# Edição dos arquivos de configuração
# =====================================================================

APELIDOS = {
    'CPU': 'MyO3CPU', 'L1I': 'BasicL1ICache', 'L1D': 'BasicL1DCache',
    'L2': 'BasicL2Cache', 'L3': 'BasicL3Cache', 'IntALU': 'MyIntALU',
    'IntMultDiv': 'MyIntMultDiv', 'FPALU': 'My_FP_ALU', 'FPMultDiv': 'My_FP_MultDiv',
    'SIMD': 'My_SIMD_Unit', 'Mem': 'MyMemUnit',
}
CACHES = ('BasicL1ICache', 'BasicL1DCache', 'BasicL2Cache', 'BasicL3Cache')
LARGURAS = ['fetchWidth', 'decodeWidth', 'renameWidth', 'dispatchWidth',
            'issueWidth', 'wbWidth', 'commitWidth']


def normalizar_chave(chave):
    """'SIMD.count' -> ('My_SIMD_Unit', 'count'); 'numROBEntries' -> ('MyO3CPU', ...).
    Chaves especiais devolvem a classe '*'."""
    chave = chave.strip()
    if chave in ('width', 'CPU.width', 'MyO3CPU.width'):
        return '*', 'width'
    if chave == 'clock':
        return '*', 'clock'
    if '.' in chave:
        classe, attr = chave.split('.', 1)
        classe = APELIDOS.get(classe, classe)
    else:
        classe, attr = 'MyO3CPU', chave
    if classe == 'BasicL1DCache' and attr in ('data_latency', 'latency'):
        return '*', 'l1d_latency'   # o construtor da L1D ignora data_latency
    return classe, attr


def formatar_valor(valor):
    """Converte o valor digitado em texto Python para o arquivo de configuração."""
    v = valor.strip()
    if re.fullmatch(r'-?\d+(\.\d+)?', v) or v in ('True', 'False'):
        return v
    if re.fullmatch(r"'[^']*'|\"[^\"]*\"", v):
        return v
    if re.fullmatch(r'\d+(\.\d+)?\s*([kKMG]i?B|B|[kMG]?Hz|ns|ps)', v):
        return "'%s'" % v
    if re.fullmatch(r'[A-Za-z_]\w*', v):
        return v + '()'                     # LTAGE -> LTAGE()
    if re.fullmatch(r'[A-Za-z_]\w*\(.*\)', v):
        return v
    raise ErroUso('não entendi o valor "%s"' % valor)


def arquivo_da_classe(pasta, classe):
    achadas = []
    for raiz, _, arquivos in os.walk(os.path.join(pasta, 'systems')):
        for nome in sorted(arquivos):
            if not nome.endswith('.py'):
                continue
            caminho = os.path.join(raiz, nome)
            with open(caminho) as f:
                texto = f.read()
            if re.search(r'^class %s\b' % re.escape(classe), texto, re.M):
                return caminho
            achadas += re.findall(r'^class (\w+)', texto, re.M)
    raise ErroUso('classe "%s" não encontrada. Classes disponíveis: %s'
                  % (classe, ', '.join(sorted(achadas))))


def bloco_da_classe(linhas, classe):
    """Devolve (linha do 'class', fim do bloco, indentação do corpo)."""
    ini = next(i for i, l in enumerate(linhas) if re.match(r'class %s\b' % re.escape(classe), l))
    fim, indent = len(linhas), None
    for j in range(ini + 1, len(linhas)):
        l = linhas[j]
        if not l.strip() or l.lstrip().startswith('#'):
            continue
        if not l[0].isspace():
            fim = j
            break
        if indent is None:
            indent = len(l) - len(l.lstrip())
    return ini, fim, indent or 4


def definir_atributo(pasta, classe, attr, valor):
    arq = arquivo_da_classe(pasta, classe)
    with open(arq) as f:
        linhas = f.read().split('\n')
    ini, fim, indent = bloco_da_classe(linhas, classe)
    padrao = re.compile(r'^(\s+)%s\s*=\s*([^#]*?)(\s*#.*)?$' % re.escape(attr))
    for i in range(ini + 1, fim):
        m = padrao.match(linhas[i])
        if m and len(m.group(1)) == indent:
            if m.group(2).strip() == valor:
                break   # mesmo valor: não reformata a linha (senão vira "outra" configuração)
            comentario = '  ' + m.group(3).strip() if m.group(3) else ''
            linhas[i] = m.group(1) + attr + ' = ' + valor + comentario
            break
    else:
        # atributo que o arquivo não define: acrescenta no começo da classe
        linhas.insert(ini + 1, ' ' * indent + '%s = %s  # adicionado por simular.py' % (attr, valor))
    with open(arq, 'w') as f:
        f.write('\n'.join(linhas))


def ler_atributo(pasta, classe, attr):
    arq = arquivo_da_classe(pasta, classe)
    with open(arq) as f:
        linhas = f.read().split('\n')
    ini, fim, indent = bloco_da_classe(linhas, classe)
    padrao = re.compile(r'^(\s+)%s\s*=\s*([^#]*?)(\s*#.*)?$' % re.escape(attr))
    for i in range(ini + 1, fim):
        m = padrao.match(linhas[i])
        if m and len(m.group(1)) == indent:
            return m.group(2).strip()
    return '(padrão do gem5)'


def substituir(arq, padrao, novo):
    with open(arq) as f:
        texto = f.read()
    texto, n = re.subn(padrao, novo, texto, count=1)
    if n != 1:
        raise ErroUso('não achei "%s" em %s' % (padrao, arq))
    with open(arq, 'w') as f:
        f.write(texto)


def inteiro(valor, nome, minimo=1, maximo=None):
    if not re.fullmatch(r'\d+', valor.strip()):
        raise ErroUso('%s tem que ser um número inteiro (recebi "%s")' % (nome, valor))
    n = int(valor)
    if n < minimo or (maximo is not None and n > maximo):
        raise ErroUso('%s tem que estar entre %d e %s (recebi %d)' % (nome, minimo, maximo, n))
    return str(n)


def aplicar(pasta, chave, valor):
    classe, attr = normalizar_chave(chave)
    sistemas = os.path.join(pasta, 'systems')
    if classe == '*':
        if attr == 'width':
            v = inteiro(valor, 'width', 1, 8)
            for a in LARGURAS:
                definir_atributo(pasta, 'MyO3CPU', a, v)
        elif attr == 'l1d_latency':
            v = inteiro(valor, 'L1D.data_latency')
            substituir(os.path.join(sistemas, 'system_manager.py'), r'(addL1L2L3\(\s*)\d+', r'\g<1>' + v)
        elif attr == 'clock':
            v = valor.strip().strip('\'"')
            substituir(os.path.join(sistemas, 'base_system.py'),
                       r"(clk_domain\.clock\s*=\s*)'[^']*'", r"\g<1>'%s'" % v)
        return
    if attr in LARGURAS:
        inteiro(valor, attr, 1, 8)
    definir_atributo(pasta, classe, attr, formatar_valor(valor))


def valor_atual(pasta, chave):
    """Valor que a configuração tem hoje, para rotular o nível da fixa/base."""
    classe, attr = normalizar_chave(chave)
    sistemas = os.path.join(pasta, 'systems')
    if classe == '*':
        if attr == 'width':
            return ler_atributo(pasta, 'MyO3CPU', 'fetchWidth')
        if attr == 'l1d_latency':
            with open(os.path.join(sistemas, 'system_manager.py')) as f:
                return re.search(r'addL1L2L3\(\s*(\d+)', f.read()).group(1)
        with open(os.path.join(sistemas, 'base_system.py')) as f:
            return re.search(r"clk_domain\.clock\s*=\s*'([^']*)'", f.read()).group(1)
    v = ler_atributo(pasta, classe, attr)
    return v.strip('\'"').replace('()', '')


def hash_pasta(pasta):
    h = hashlib.sha1()
    for raiz, dirs, arquivos in os.walk(pasta):
        dirs.sort()
        for nome in sorted(arquivos):
            if nome.endswith('.py'):
                caminho = os.path.join(raiz, nome)
                h.update(os.path.relpath(caminho, pasta).encode())
                with open(caminho, 'rb') as f:
                    h.update(f.read())
    return h.hexdigest()


def hash_arquivo(caminho):
    with open(caminho, 'rb') as f:
        return hashlib.sha1(f.read()).hexdigest()


def preparar_config(nome, origem, mudancas, descricao, hash_origem=None):
    """Cria configs/<nome> = configs/<origem> + mudanças.
    Se o resultado for idêntico à origem, não cria nada e devolve a origem.
    Devolve (nome efetivo, hash)."""
    destino = os.path.join(CONFIGS, nome)
    if os.path.exists(destino) and not os.path.exists(os.path.join(destino, MARCA)):
        raise ErroUso('configs/%s já existe e não foi criada por este script. '
                      'Renomeiem ou apaguem essa pasta (o script a recria).' % nome)
    tmp = os.path.join(CONFIGS, '.tmp_' + nome)
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    shutil.copytree(os.path.join(CONFIGS, origem), tmp,
                    ignore=shutil.ignore_patterns('*.pyc', '__pycache__', MARCA))
    try:
        for chave, valor in mudancas:
            aplicar(tmp, chave, valor)
    except Exception:
        shutil.rmtree(tmp)
        raise
    h = hash_pasta(tmp)
    if hash_origem is not None and h == hash_origem:
        shutil.rmtree(tmp)
        return origem, h
    with open(os.path.join(tmp, MARCA), 'w') as f:
        f.write(descricao + '\n')
    if os.path.exists(destino):
        if hash_pasta(destino) == h:
            shutil.rmtree(tmp)
            return nome, h
        shutil.rmtree(destino)
    os.rename(tmp, destino)
    return nome, h


def slug(texto):
    texto = texto.replace('()', '').replace('=', '-').replace('+', '_')
    return re.sub(r'[^A-Za-z0-9._-]', '', texto)


# =====================================================================
# Programas
# =====================================================================

class Programa:
    def __init__(self, nome, exe, args):
        self.nome, self.exe, self.args = nome, exe, args
        self.saida_nativa = None   # linhas da execução nativa, para validar o gem5

    def rodar_nativo(self):
        try:
            p = subprocess.run([self.exe] + self.args.split(), stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, timeout=600, cwd=RAIZ)
        except Exception as e:
            aviso('%s não rodou nativo (%s): a saída do gem5 não será conferida' % (self.nome, e))
            return
        if p.returncode != 0:
            aviso('%s não rodou nativo (código %d; foi compilado com m5ops?): a saída do '
                  'gem5 não será conferida' % (self.nome, p.returncode))
            return
        self.saida_nativa = p.stdout.decode(errors='replace').splitlines()


def ler_programas(arq):
    if not os.path.exists(arq):
        raise ErroUso('arquivo de programas %s não existe' % arq)
    programas = []
    with open(arq) as f:
        for linha in f:
            linha = linha.split('#', 1)[0].strip()
            if not linha:
                continue
            partes = linha.split()
            if len(partes) < 2:
                raise ErroUso('linha inválida em %s: "%s" (formato: nome executável [argumentos])'
                              % (arq, linha))
            exe = os.path.normpath(os.path.join(RAIZ, partes[1]))
            if not os.path.isfile(exe):
                aviso('%s: executável %s não existe (compile primeiro). Pulando.'
                      % (partes[0], os.path.relpath(exe, RAIZ)))
                continue
            programas.append(Programa(partes[0], exe, ' '.join(partes[2:])))
    if not programas:
        raise ErroUso('nenhum programa para simular (veja %s)' % os.path.relpath(arq, RAIZ))
    return programas


# =====================================================================
# Rodar o gem5
# =====================================================================

def pasta_resultado(cfg, prog):
    return os.path.join(RESULTADOS, cfg, prog.nome)


def chave_execucao(cfg_hash, prog):
    return hashlib.sha1((cfg_hash + hash_arquivo(prog.exe) + prog.args).encode()).hexdigest()


def stats_completo(pasta):
    caminho = os.path.join(pasta, 'stats.txt')
    if not os.path.exists(caminho):
        return False
    with open(caminho, errors='replace') as f:
        return 'End Simulation Statistics' in f.read()


def ja_feita(cfg, cfg_hash, prog):
    pasta = pasta_resultado(cfg, prog)
    marcador = os.path.join(pasta, '.chave')
    if not (stats_completo(pasta) and os.path.exists(marcador)):
        return False
    with open(marcador) as f:
        return f.read().strip() == chave_execucao(cfg_hash, prog)


def simular(cfg, cfg_hash, prog):
    pasta = pasta_resultado(cfg, prog)
    if os.path.exists(pasta):
        shutil.rmtree(pasta)
    os.makedirs(pasta)
    cmd = [GEM5, '-r', '--outdir=' + pasta, os.path.join('configs', cfg, 'simulate.py'),
           'run-benchmark', '-c', os.path.relpath(prog.exe, RAIZ)]
    if prog.args:
        cmd += ['-o', prog.args]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    inicio = time.time()
    with open(os.path.join(pasta, 'gem5.log'), 'w') as log:
        log.write(' '.join(cmd) + '\n\n')
        log.flush()
        p = subprocess.run(cmd, cwd=RAIZ, stdout=log, stderr=subprocess.STDOUT, env=env)
    duracao = time.time() - inicio
    simout = os.path.join(pasta, 'simout')
    terminou = False
    if os.path.exists(simout):
        with open(simout, errors='replace') as f:
            terminou = 'exiting with last active thread context' in f.read()
    ok = p.returncode == 0 and terminou and stats_completo(pasta)
    if ok:
        with open(os.path.join(pasta, '.chave'), 'w') as f:
            f.write(chave_execucao(cfg_hash, prog))
    return ok, duracao


def rodar_todas(tarefas, jobs, refazer):
    """tarefas: lista de (cfg, cfg_hash, prog), sem repetição."""
    pendentes = [t for t in tarefas if refazer or not ja_feita(*t)]
    print('\n%d simulações: %d reaproveitadas, %d para rodar (%d em paralelo)'
          % (len(tarefas), len(tarefas) - len(pendentes), len(pendentes), jobs))
    if not pendentes:
        return
    trava = threading.Lock()
    feitas = [0]
    inicio = time.time()

    def uma(t):
        cfg, cfg_hash, prog = t
        ok, dur = simular(cfg, cfg_hash, prog)
        with trava:
            feitas[0] += 1
            estado = 'ok' if ok else 'FALHOU (ver resultados/%s/%s/gem5.log e simout)' % (cfg, prog.nome)
            print('  [%d/%d] %-45s %-10s %s em %.0f s'
                  % (feitas[0], len(pendentes), cfg, prog.nome, estado, dur), flush=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as ex:
        list(ex.map(uma, pendentes))
    print('Simulações terminadas em %.1f min.' % ((time.time() - inicio) / 60))


# =====================================================================
# Leitura dos resultados
# =====================================================================

def ler_stats(caminho):
    """Lê a primeira seção do stats.txt (com m5_dump_stats, é o trecho medido)."""
    valores, dentro = {}, False
    with open(caminho, errors='replace') as f:
        for linha in f:
            if 'Begin Simulation Statistics' in linha:
                dentro = True
                continue
            if 'End Simulation Statistics' in linha:
                break
            if not dentro:
                continue
            partes = linha.split()
            if len(partes) >= 2:
                try:
                    valores[partes[0]] = float(partes[1])
                except ValueError:
                    pass
    return valores


def ler_ini(caminho):
    d, secao = {}, None
    with open(caminho, errors='replace') as f:
        for linha in f:
            linha = linha.rstrip('\n')
            if linha.startswith('[') and linha.endswith(']'):
                secao = linha[1:-1]
            elif secao and '=' in linha:
                k, v = linha.split('=', 1)
                d[(secao, k)] = v
    return d


def diferencas_ini(a, b):
    """O que mudou do config.ini a para o b (ignora o processo simulado)."""
    saida = []
    for chave in sorted(set(a) | set(b)):
        if 'workload' in chave[0]:
            continue
        va, vb = a.get(chave, '(não existe)'), b.get(chave, '(não existe)')
        if va != vb:
            saida.append('%s.%s: %s → %s' % (chave[0], chave[1], va, vb))
    return saida


def contagem_fus(ini):
    """opClass -> nº de unidades funcionais que a executam."""
    contagem = {}
    for (secao, k), v in ini.items():
        m = re.match(r'(system\.cpu\.fuPool\.FUList\d+)\.opList\d*$', secao)
        if m and k == 'opClass':
            contagem[v] = int(ini.get((m.group(1), 'count'), '0'))
    return contagem


def num(x):
    """True se x é um número válido (não None, não NaN)."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    return not math.isnan(x)


def metricas(stats, ini):
    g = lambda k: stats.get(k, NAN)
    ciclos = g('system.cpu.numCycles')
    insts = g('system.cpu.committedInsts')
    ops = g('system.cpu.committedOps')

    def por_kciclo(k):
        # o gem5 omite do stats.txt os contadores de eventos que ficaram em zero
        return 1000.0 * stats.get(k, 0.0) / ciclos if ciclos else NAN

    def classes(prefixo):
        d = {k.split('::', 1)[1]: v for k, v in stats.items() if k.startswith(prefixo)}
        d.pop('total', None)
        return d

    op = classes('system.cpu.commit.op_class_0::')
    total_op = sum(op.values()) or NAN
    mem = sum(v for c, v in op.items() if 'Mem' in c)
    fp = sum(v for c, v in op.items() if 'Mem' not in c and (c.startswith('Float') or c.startswith('SimdFloat')))
    inteiras = sum(v for c, v in op.items() if c.startswith('Int'))
    fu = classes('system.cpu.iq.fu_full::')
    fu_total = sum(fu.values())
    condp = g('system.cpu.branchPred.condPredicted')
    br_commit = g('system.cpu.commit.branches')
    return {
        'tempo_ms': 1000.0 * g('sim_seconds'),
        'ipc': g('system.cpu.ipc'),
        'insts_M': insts / 1e6,
        'ops_M': ops / 1e6,
        'ciclos_M': ciclos / 1e6,
        'ops_por_inst': ops / insts if insts else NAN,
        'mix_int': 100.0 * inteiras / total_op,
        'mix_fp': 100.0 * fp / total_op,
        'mix_mem': 100.0 * mem / total_op,
        'miss_l1i': 100.0 * g('system.cpu.icache.overall_miss_rate::total'),
        'miss_l1d': 100.0 * g('system.cpu.dcache.overall_miss_rate::total'),
        'miss_l2': 100.0 * g('system.l2cache.overall_miss_rate::total'),
        'miss_l3': 100.0 * g('system.l3cache.overall_miss_rate::total'),
        # misses por 1000 instruções: comparável entre níveis (a taxa da L3 parece enorme
        # porque quase só chegam lá os misses compulsórios)
        'l1d_mpki': 1000.0 * g('system.cpu.dcache.overall_misses::total') / insts if insts else NAN,
        'l2_mpki': 1000.0 * g('system.l2cache.overall_misses::total') / insts if insts else NAN,
        'l3_mpki': 1000.0 * g('system.l3cache.overall_misses::total') / insts if insts else NAN,
        # condPredicted é contado na busca: inclui desvios do caminho errado, que depois são
        # descartados. Por isso 'erro_bp' cai com a largura mesmo com o preditor igual.
        'erro_bp': 100.0 * g('system.cpu.branchPred.condIncorrect') / condp if condp else NAN,
        # Taxa sobre os desvios que chegam ao commit (o fluxo real do programa).
        # commit.branches conta todos os desvios (condicionais e incondicionais).
        'erro_bp_commit': 100.0 * g('system.cpu.commit.branchMispredicts') / br_commit if br_commit else NAN,
        'mpki': 1000.0 * g('system.cpu.commit.branchMispredicts') / insts if insts else NAN,
        'busca_por_commit': g('system.cpu.fetch.Insts') / insts if insts else NAN,
        'desvios': 100.0 * br_commit / insts if insts else NAN,
        'rob_full_pk': por_kciclo('system.cpu.rename.ROBFullEvents'),
        'iq_full_pk': por_kciclo('system.cpu.rename.IQFullEvents'),
        'lq_full_pk': por_kciclo('system.cpu.rename.LQFullEvents'),
        'sq_full_pk': por_kciclo('system.cpu.rename.SQFullEvents'),
        'reg_full_pk': por_kciclo('system.cpu.rename.FullRegisterEvents'),
        'fu_full_pk': 1000.0 * fu_total / ciclos if ciclos else NAN,
        'fu_top': max(fu, key=fu.get) if fu_total > 0 else '-',
        'host_s': g('host_seconds'),
    }


ROTULOS = [
    ('tempo_ms', 'tempo (ms)', 3), ('ipc', 'IPC', 3), ('insts_M', 'instruções (M)', 2),
    ('ops_M', 'micro-ops (M)', 2), ('ciclos_M', 'ciclos (M)', 2), ('ops_por_inst', 'uops/inst', 2),
    ('mix_int', '% uops int', 1), ('mix_fp', '% uops fp', 1), ('mix_mem', '% uops mem', 1),
    ('miss_l1i', 'miss L1I %', 2), ('miss_l1d', 'miss L1D %', 2), ('miss_l2', 'miss L2 %', 1),
    ('miss_l3', 'miss L3 %', 1), ('l1d_mpki', 'miss L1D/1000 inst', 2),
    ('l2_mpki', 'miss L2/1000 inst', 2), ('l3_mpki', 'miss L3/1000 inst', 2),
    ('erro_bp', 'erro preditor % (na busca, inclui caminho errado)', 2),
    ('erro_bp_commit', 'erro preditor % (comitados, incl. incondicionais)', 2),
    ('mpki', 'erros/1000 inst (MPKI)', 2), ('busca_por_commit', 'inst buscadas / comitada', 2),
    ('desvios', 'desvios/100 inst', 1),
    ('rob_full_pk', 'ROB cheio', 0), ('iq_full_pk', 'IQ cheia', 0), ('lq_full_pk', 'LQ cheia', 0),
    ('sq_full_pk', 'SQ cheia', 0), ('reg_full_pk', 'sem registrador', 0),
    ('fu_full_pk', 'FU ocupada', 0), ('fu_top', 'FU mais disputada', None), ('host_s', 'host (s)', 0),
]
ROTULO = {k: (r, c) for k, r, c in ROTULOS}


class Resultado:
    def __init__(self, cfg, prog):
        pasta = pasta_resultado(cfg, prog)
        self.cfg, self.prog = cfg, prog
        self.ok = stats_completo(pasta)
        self.m, self.ini, self.saida_ok = {}, {}, None
        if not self.ok:
            return
        self.ini = ler_ini(os.path.join(pasta, 'config.ini'))
        self.m = metricas(ler_stats(os.path.join(pasta, 'stats.txt')), self.ini)
        if prog.saida_nativa is not None:
            with open(os.path.join(pasta, 'simout'), errors='replace') as f:
                sim = f.read().splitlines()
            j = 0
            for linha in sim:
                if j < len(prog.saida_nativa) and linha == prog.saida_nativa[j]:
                    j += 1
            self.saida_ok = j == len(prog.saida_nativa)

    def __getitem__(self, k):
        return self.m.get(k, NAN)


# =====================================================================
# Tabelas
# =====================================================================

def fmt(x, casas=2):
    if isinstance(x, str):
        return x
    if x is None or not num(x):
        return '–'
    return '%.*f' % (casas, x)


def tabela(cabecalho, linhas):
    linhas = [[str(c) for c in l] for l in linhas]
    larg = [max([len(cabecalho[i])] + [len(l[i]) for l in linhas]) for i in range(len(cabecalho))]
    def linha(cels):
        return '| ' + ' | '.join(c.ljust(larg[0]) if i == 0 else c.rjust(larg[i])
                                 for i, c in enumerate(cels)) + ' |'
    sep = '|' + '|'.join(('-' * (w + 2)) if i == 0 else ('-' * (w + 1) + ':') for i, w in enumerate(larg)) + '|'
    return '\n'.join([linha(cabecalho), sep] + [linha(l) for l in linhas])


def media_arit(xs):
    return sum(xs) / len(xs) if xs and all(num(x) for x in xs) else NAN


def media_harm(xs):
    return len(xs) / sum(1.0 / x for x in xs) if xs and all(num(x) and x > 0 for x in xs) else NAN


def media_geo(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs and all(num(x) and x > 0 for x in xs) else NAN


def categoria(chave):
    classe, attr = normalizar_chave(chave.split('+')[0])   # chave composta: vale a primeira
    if classe in CACHES or attr == 'l1d_latency':
        return 'memoria'
    if attr == 'branchPred' or attr.endswith('Delay'):
        return 'controle'
    if attr == 'clock':
        return 'clock'
    return 'computacao'


APOIO = {
    'memoria': ['miss_l1d', 'miss_l2', 'miss_l3', 'mix_mem'],
    'controle': ['erro_bp_commit', 'mpki', 'busca_por_commit', 'erro_bp', 'desvios'],
    'computacao': ['rob_full_pk', 'iq_full_pk', 'sq_full_pk', 'reg_full_pk', 'fu_full_pk', 'fu_top'],
    'clock': ['ciclos_M', 'miss_l1d', 'miss_l2'],
}


# =====================================================================
# Diagnóstico (gargalos e sugestões)
# =====================================================================

def bytes_para_texto(b):
    b = int(b)
    if b >= 1 << 20 and b % (1 << 20) == 0:
        return '%dMB' % (b >> 20)
    return '%dkB' % (b >> 10)


def niveis_sugeridos(atual):
    if atual <= 4:
        return [atual, atual + 1, atual + 2, atual + 3]
    return [atual, int(round(atual * 1.5)), atual * 2, atual * 3]


def chave_da_fu(classe_op):
    if classe_op.startswith('Simd'):
        return 'SIMD.count'
    if classe_op == 'IntAlu':
        return 'IntALU.count'
    if classe_op in ('IntMult', 'IntDiv'):
        return 'IntMultDiv.count'
    if classe_op in ('FloatAdd', 'FloatCmp', 'FloatCvt'):
        return 'FPALU.count'
    if classe_op in ('FloatMult', 'FloatDiv', 'FloatSqrt'):
        return 'FPMultDiv.count'
    return 'Mem.count'


def dicas(r):
    """Lista de (texto, spec sugerida) ordenada pela intensidade do gargalo."""
    m, ini = r.m, r.ini
    cpu = lambda k, padrao: int(ini.get(('system.cpu', k), padrao))
    regs = 'numPhysFloatRegs' if m['mix_fp'] > 15 else 'numPhysIntRegs'
    eventos = [
        ('reg_full_pk', 'faltam registradores físicos para renomear', regs, cpu(regs, 96)),
        ('rob_full_pk', 'ROB cheio', 'numROBEntries', cpu('numROBEntries', 96)),
        ('iq_full_pk', 'fila de instruções (IQ) cheia', 'numIQEntries', cpu('numIQEntries', 32)),
        ('sq_full_pk', 'store queue cheia', 'SQEntries', cpu('SQEntries', 12)),
        ('lq_full_pk', 'load queue cheia', 'LQEntries', cpu('LQEntries', 20)),
    ]
    saida = []
    for k, txt, chave, atual in eventos:
        if num(m[k]) and m[k] >= 10:
            saida.append((m[k], '%s: %.0f eventos/1000 ciclos' % (txt, m[k]),
                          '%s=%s' % (chave, ','.join(map(str, niveis_sugeridos(atual))))))
    if num(m['fu_full_pk']) and m['fu_full_pk'] >= 10:
        chave = chave_da_fu(m['fu_top'])
        atual = contagem_fus(ini).get(m['fu_top'], 1)
        saida.append((m['fu_full_pk'], 'unidade funcional ocupada: %.0f eventos/1000 ciclos (mais: %s)'
                      % (m['fu_full_pk'], m['fu_top']),
                      '%s=%s' % (chave, ','.join(map(str, niveis_sugeridos(atual))))))
    saida.sort(key=lambda d: -d[0])
    saida = [(t, s) for _, t, s in saida]
    if num(m['erro_bp_commit']) and m['erro_bp_commit'] >= 3:
        saida.append(('o preditor erra %.1f%% dos desvios comitados (%.1f erros/1000 inst)'
                      % (m['erro_bp_commit'], m['mpki']),
                      'branchPred=LocalBP,BiModeBP,TournamentBP,LTAGE'))
    if num(m['miss_l1d']) and m['miss_l1d'] >= 3:
        b = int(ini.get(('system.cpu.dcache', 'size'), 32768))
        saida.append(('miss da L1D de %.1f%%' % m['miss_l1d'],
                      'L1D.size=' + ','.join(bytes_para_texto(b * f) for f in (0.5, 1, 2, 4))))
    if num(m['miss_l2']) and m['miss_l2'] >= 20 and num(m['miss_l1d']) and m['miss_l1d'] >= 1:
        b = int(ini.get(('system.l2cache', 'size'), 262144))
        saida.append(('miss da L2 de %.0f%% (com %.1f%% de miss na L1D)' % (m['miss_l2'], m['miss_l1d']),
                      'L2.size=' + ','.join(bytes_para_texto(b * f) for f in (0.5, 1, 2, 4))))
    largura = cpu('issueWidth', 2)
    uops_ciclo = m['ipc'] * m['ops_por_inst']   # as larguras contam micro-ops, não instruções
    if num(uops_ciclo) and uops_ciclo >= 0.6 * largura:
        saida.append(('%.2f micro-ops por ciclo, perto da largura %d do pipeline' % (uops_ciclo, largura),
                      'width=' + ','.join(str(w) for w in sorted({largura, min(8, largura * 2), min(8, largura * 3), 8}))))
    return saida


def secao_diagnostico(origem, programas):
    linhas_md = ['## Gargalos na configuração `%s`' % origem, '']
    cols = ['ipc', 'tempo_ms', 'insts_M', 'ops_por_inst', 'mix_int', 'mix_fp', 'mix_mem',
            'miss_l1d', 'miss_l2', 'miss_l3', 'erro_bp_commit', 'mpki', 'busca_por_commit',
            'rob_full_pk', 'iq_full_pk',
            'sq_full_pk', 'reg_full_pk', 'fu_full_pk', 'fu_top']
    res = [Resultado(origem, p) for p in programas]
    linhas = []
    for c in cols:
        linhas.append([ROTULO[c][0]] + [fmt(r[c], ROTULO[c][1]) if r.ok else 'falhou' for r in res])
    linhas_md.append(tabela(['métrica'] + [p.nome for p in programas], linhas))
    linhas_md += ['', '"ROB cheio", "IQ cheia" etc.: vezes que o rename travou por aquela estrutura, '
                  'a cada 1000 ciclos. É um indicador de pressão, não o número de ciclos perdidos.', '']
    todas = []
    for r in res:
        if not r.ok:
            continue
        linhas_md.append('**%s**:' % r.prog.nome)
        ds = dicas(r)
        if not ds:
            linhas_md.append('- nenhum gargalo forte nos indicadores')
        for texto, spec in ds:
            linhas_md.append('- %s → testar `%s`' % (texto, spec))
            if spec not in todas:
                todas.append(spec)
        linhas_md.append('')
    if todas:
        de = '' if origem == 'base' else ' --de %s' % origem
        linhas_md += ['Para testar todas as sugestões, uma de cada vez:', '', '```',
                      'scripts/simular.sh explorar%s %s' % (de, ' '.join('-p "%s"' % s for s in todas)),
                      '```', '']
    return linhas_md


# =====================================================================
# Níveis dos parâmetros
# =====================================================================

class Nivel:
    def __init__(self, rotulo, cfg, cfg_hash, eh_origem):
        self.rotulo, self.cfg, self.hash, self.eh_origem = rotulo, cfg, cfg_hash, eh_origem


def numero_do_rotulo(r):
    m = re.fullmatch(r"'?(\d+(?:\.\d+)?)\s*([kKMG]?)i?(B|Hz)?'?", r.strip())
    if not m:
        return None
    mult = {'': 1, 'k': 1e3, 'K': 1e3, 'M': 1e6, 'G': 1e9}[m.group(2)]
    return float(m.group(1)) * mult


def montar_niveis(spec, origem, hash_origem, mudancas_origem):
    """spec = "CHAVE=v1,v2" ou, para mudar várias chaves no mesmo nível,
    "CHAVE1+CHAVE2=a1+a2,b1+b2"."""
    if '=' not in spec:
        raise ErroUso('parâmetro "%s" sem "=" (formato: CHAVE=v1,v2,v3)' % spec)
    chave, valores = spec.split('=', 1)
    chave = chave.strip()
    chaves = [c.strip() for c in chave.split('+')]
    if not all(chaves):
        raise ErroUso('chave composta inválida em "%s"' % spec)
    valores = [v.strip() for v in valores.split(',') if v.strip()]
    if not valores:
        raise ErroUso('parâmetro "%s" sem valores' % spec)
    niveis = []
    for v in valores:
        partes = [x.strip() for x in v.split('+')]
        if len(partes) != len(chaves):
            raise ErroUso('em "%s", o nível "%s" tem %d valor(es) para %d chave(s) (%s)'
                          % (spec, v, len(partes), len(chaves), chave))
        desc = 'configs/%s + %s=%s\n(%s)' % (origem, chave, v,
                                              '; '.join('%s=%s' % m for m in mudancas_origem) or 'base')
        cfg, h = preparar_config('%s__%s-%s' % (origem, slug(chave), slug(v)), origem,
                                 list(zip(chaves, partes)), desc, hash_origem)
        niveis.append(Nivel(v, cfg, h, h == hash_origem))
    if not any(n.eh_origem for n in niveis):
        atual = '+'.join(valor_atual(os.path.join(CONFIGS, origem), c) for c in chaves)
        niveis.append(Nivel(atual, origem, hash_origem, True))
        nums = [numero_do_rotulo(n.rotulo) for n in niveis]
        if all(x is not None for x in nums):
            niveis.sort(key=lambda n: numero_do_rotulo(n.rotulo))
        else:
            niveis.insert(0, niveis.pop())
    return chave, niveis


def rotulo_nivel(n, origem):
    return '%s (%s)' % (n.rotulo, origem) if n.eh_origem else n.rotulo


def secao_parametro(i, chave, niveis, origem, programas, csv_param):
    md = ['## Parâmetro %d: `%s`' % (i, chave), '',
          'Níveis: %s. Categoria: %s.' % (', '.join(rotulo_nivel(n, origem) for n in niveis),
                                          categoria(chave)), '']
    res = {(n.cfg, p.nome): Resultado(n.cfg, p) for n in niveis for p in programas}
    base_n = next(n for n in niveis if n.eh_origem)

    # IPC
    linhas = []
    for n in niveis:
        ipcs = [res[(n.cfg, p.nome)]['ipc'] for p in programas]
        ref = media_arit([res[(base_n.cfg, p.nome)]['ipc'] for p in programas])
        ma = media_arit(ipcs)
        linhas.append([rotulo_nivel(n, origem)] + [fmt(x, 3) for x in ipcs] +
                      [fmt(ma, 3), fmt(media_harm(ipcs), 3),
                       fmt(100.0 * (ma / ref - 1), 1) if num(ma) and num(ref) else '–'])
    md += ['### IPC', '', tabela(['nível'] + [p.nome for p in programas] +
                                 ['média aritm.', 'média harm.', 'Δ média vs %s (%%)' % origem], linhas), '']

    # Tempo
    linhas = []
    for n in niveis:
        tempos = [res[(n.cfg, p.nome)]['tempo_ms'] for p in programas]
        speedups = [res[(base_n.cfg, p.nome)]['tempo_ms'] / t if num(t) and t else NAN
                    for p, t in zip(programas, tempos)]
        linhas.append([rotulo_nivel(n, origem)] + [fmt(x, 3) for x in tempos] + [fmt(media_geo(speedups), 3)])
    md += ['### Tempo de execução (ms)', '',
           tabela(['nível'] + [p.nome for p in programas] + ['speedup médio vs %s (geom.)' % origem], linhas), '']

    # Métricas de apoio por programa
    cols = APOIO[categoria(chave)] + ['insts_M']
    for p in programas:
        linhas = []
        ref = res[(base_n.cfg, p.nome)]
        for n in niveis:
            r = res[(n.cfg, p.nome)]
            if not r.ok:
                linhas.append([rotulo_nivel(n, origem), 'falhou'] + [''] * (len(cols) + 2))
                continue
            dipc = 100.0 * (r['ipc'] / ref['ipc'] - 1) if ref.ok else NAN
            linhas.append([rotulo_nivel(n, origem), fmt(r['ipc'], 3), fmt(dipc, 1), fmt(r['tempo_ms'], 3)] +
                          [fmt(r[c], ROTULO[c][1]) for c in cols])
        md += ['### %s: métricas de apoio' % p.nome, '',
               tabela(['nível', 'IPC', 'ΔIPC %', 'tempo (ms)'] + [ROTULO[c][0] for c in cols], linhas), '']

    # Conferência: o parâmetro mudou mesmo?
    md += ['### Conferência: o que mudou no config.ini em relação a `%s`' % origem, '']
    p0 = programas[0]
    for n in niveis:
        if n.eh_origem:
            continue
        a, b = res[(base_n.cfg, p0.nome)], res[(n.cfg, p0.nome)]
        if not (a.ok and b.ok):
            md.append('- %s: sem resultado para conferir' % n.rotulo)
            continue
        dif = diferencas_ini(a.ini, b.ini)
        if not dif:
            md.append('- **%s: ATENÇÃO, nenhuma diferença no config.ini: a mudança não teve efeito!**' % n.rotulo)
        else:
            md.append('- %s: %s' % (n.rotulo, '; '.join(dif[:6]) + (' …' if len(dif) > 6 else '')))
    md.append('')

    # CSV no formato da Figura 2 (uma linha por nível)
    with open(csv_param, 'w') as f:
        f.write(','.join(['nivel', 'eh_' + origem] + ['ipc_' + p.nome for p in programas] +
                         ['ipc_media', 'ipc_media_harm'] + ['tempo_ms_' + p.nome for p in programas]) + '\n')
        for n in niveis:
            ipcs = [res[(n.cfg, p.nome)]['ipc'] for p in programas]
            tempos = [res[(n.cfg, p.nome)]['tempo_ms'] for p in programas]
            f.write(','.join(['"%s"' % n.rotulo, '1' if n.eh_origem else '0'] +
                             ['%.6g' % x for x in ipcs] + ['%.6g' % media_arit(ipcs), '%.6g' % media_harm(ipcs)] +
                             ['%.6g' % x for x in tempos]) + '\n')
    return md, res


def secao_avisos_saida(resultados):
    ruins = sorted({(r.cfg, r.prog.nome) for r in resultados if r.ok and r.saida_ok is False})
    falhas = sorted({(r.cfg, r.prog.nome) for r in resultados if not r.ok})
    md = []
    if ruins:
        md += ['## ATENÇÃO: saída do gem5 diferente da nativa', '',
               'Esses resultados não valem até descobrirem o porquê (no gem5 da VM, a lrint() erra com números negativos):', '']
        md += ['- resultados/%s/%s/simout' % c for c in ruins] + ['']
    if falhas:
        md += ['## ATENÇÃO: simulações que falharam', '']
        md += ['- resultados/%s/%s/gem5.log' % c for c in falhas] + ['']
    return md


def escrever_csv(caminho, linhas_meta, resultados):
    chaves = [k for k, _, _ in ROTULOS]
    with open(caminho, 'w') as f:
        f.write(','.join(['parametro', 'nivel', 'config', 'programa', 'saida_confere'] + chaves) + '\n')
        for (param, nivel), r in zip(linhas_meta, resultados):
            vals = [('%s' % r[k]) if k == 'fu_top' else ('%.6g' % r[k]) for k in chaves] if r.ok else [''] * len(chaves)
            conf = {True: 'sim', False: 'NAO', None: ''}[r.saida_ok]
            f.write(','.join(['"%s"' % param, '"%s"' % nivel, r.cfg, r.prog.nome, conf] + vals) + '\n')


# =====================================================================
# Modos
# =====================================================================

def ler_fixa(arq):
    if not os.path.exists(arq):
        raise ErroUso('%s não existe. Crie com uma mudança por linha (CHAVE=valor).'
                      % os.path.relpath(arq, RAIZ))
    mudancas = []
    with open(arq) as f:
        for linha in f:
            linha = linha.split('#', 1)[0].strip()
            if not linha:
                continue
            if '=' not in linha or ',' in linha:
                raise ErroUso('linha inválida em %s: "%s" (uma mudança por linha: CHAVE=valor)'
                              % (os.path.relpath(arq, RAIZ), linha))
            chave, valor = linha.split('=', 1)
            mudancas.append((chave.strip(), valor.strip()))
    return mudancas


def preparar_origem(origem, arq_fixa):
    """Devolve (nome, hash, mudanças em relação à base)."""
    if origem == 'base':
        return 'base', hash_pasta(os.path.join(CONFIGS, 'base')), []
    mudancas = ler_fixa(arq_fixa)
    if len(mudancas) < 3:
        aviso('a fixa tem %d mudança(s) em relação à base; o enunciado pede pelo menos 3' % len(mudancas))
    hash_base = hash_pasta(os.path.join(CONFIGS, 'base'))
    desc = 'configs/base + %s (de %s)' % ('; '.join('%s=%s' % m for m in mudancas),
                                          os.path.relpath(arq_fixa, RAIZ))
    nome, h = preparar_config('fixa', 'base', mudancas, desc, hash_base)
    if nome == 'base':
        raise ErroUso('a fixa ficou idêntica à base: confiram %s' % os.path.relpath(arq_fixa, RAIZ))
    return nome, h, mudancas


def executar(args):
    if not os.path.exists(GEM5):
        raise ErroUso('gem5 não encontrado em %s (defina a variável GEM5)' % GEM5)
    programas = ler_programas(args.programas)
    for p in programas:
        p.rodar_nativo()

    if args.modo == 'campanha':
        args.de = 'fixa'
        if len(args.p) != 3:
            aviso('o enunciado pede 3 parâmetros; foram passados %d' % len(args.p))
    if args.modo in ('campanha', 'explorar') and not args.p:
        raise ErroUso('passe pelo menos um parâmetro com -p "CHAVE=v1,v2,..."')
    if args.modo == 'diagnostico':
        args.p = []

    origem, hash_origem, mud_origem = preparar_origem(args.de, args.fixa)
    hash_base = hash_pasta(os.path.join(CONFIGS, 'base'))
    params = [montar_niveis(spec, origem, hash_origem, mud_origem) for spec in args.p]

    # lista de simulações (sem repetir configurações iguais)
    cfgs = [(origem, hash_origem)]
    if args.modo == 'campanha':
        cfgs.insert(0, ('base', hash_base))
    for _, niveis in params:
        cfgs += [(n.cfg, n.hash) for n in niveis]
    vistos, tarefas = set(), []
    for cfg, h in cfgs:
        if cfg not in vistos:
            vistos.add(cfg)
            tarefas += [(cfg, h, p) for p in programas]

    print('\nProgramas: ' + ', '.join('%s (%s %s)' % (p.nome, os.path.relpath(p.exe, RAIZ), p.args)
                                      for p in programas))
    print('Configurações: ' + ', '.join(sorted(vistos)))
    if args.so_mostrar:
        print('(--so-mostrar: nada foi simulado)')
        return
    rodar_todas(tarefas, args.jobs, args.refazer)

    # relatório
    saida = os.path.join(RESULTADOS, args.saida or args.modo)
    os.makedirs(saida, exist_ok=True)
    md = ['# %s a partir de `%s`' % (args.modo.capitalize(), origem), '',
          'Gerado em %s.' % time.strftime('%d/%m/%Y %H:%M'), '',
          'Programas: ' + '; '.join('`%s %s`' % (os.path.relpath(p.exe, RAIZ), p.args) for p in programas), '']
    todos, meta = [], []

    if args.modo == 'campanha':
        md += ['## Base → fixa', '', 'Mudanças em `%s`: ' % os.path.relpath(args.fixa, RAIZ) +
               ', '.join('`%s=%s`' % m for m in mud_origem) + '.', '']
        linhas = []
        for p in programas:
            rb, rf = Resultado('base', p), Resultado('fixa', p)
            todos += [rb, rf]
            meta += [('base', 'base'), ('fixa', 'fixa')]
            sp = rb['tempo_ms'] / rf['tempo_ms'] if rb.ok and rf.ok else NAN
            linhas.append([p.nome, fmt(rb['ipc'], 3), fmt(rf['ipc'], 3), fmt(rb['tempo_ms'], 3),
                           fmt(rf['tempo_ms'], 3), fmt(sp, 3)])
        md += [tabela(['programa', 'IPC base', 'IPC fixa', 'tempo base (ms)', 'tempo fixa (ms)', 'speedup'], linhas), '']
        rb, rf = Resultado('base', programas[0]), Resultado('fixa', programas[0])
        if rb.ok and rf.ok:
            md += ['No config.ini: ' + '; '.join(diferencas_ini(rb.ini, rf.ini)), '']

    md += secao_diagnostico(origem, programas)
    if args.modo == 'diagnostico':
        todos += [Resultado(origem, p) for p in programas]
        meta += [(origem, origem)] * len(programas)

    ranking = []
    for i, (chave, niveis) in enumerate(params, 1):
        sec, res = secao_parametro(i, chave, niveis, origem, programas,
                                   os.path.join(saida, 'parametro%d.csv' % i))
        md += sec
        ref = {p.nome: res[(origem, p.nome)] for p in programas}
        for n in niveis:
            for p in programas:
                todos.append(res[(n.cfg, p.nome)])
                meta.append((chave, n.rotulo))
            if not n.eh_origem:
                sps = [ref[p.nome]['tempo_ms'] / res[(n.cfg, p.nome)]['tempo_ms']
                       if res[(n.cfg, p.nome)].ok and ref[p.nome].ok else NAN for p in programas]
                ranking.append(('%s=%s' % (chave, n.rotulo), sps,
                                media_arit([res[(n.cfg, p.nome)]['ipc'] for p in programas])))

    if args.modo == 'explorar' and ranking:
        ranking.sort(key=lambda r: -(media_geo(r[1]) if num(media_geo(r[1])) else -1))
        ref_ipc = media_arit([Resultado(origem, p)['ipc'] for p in programas])
        linhas = [[mud] + [fmt(s, 3) for s in sps] + [fmt(media_geo(sps), 3), fmt(ipc, 3)]
                  for mud, sps, ipc in ranking]
        md[md.index('## Gargalos na configuração `%s`' % origem):0] = [
            '## Ranking: cada mudança sozinha, em relação a `%s`' % origem, '',
            'Speedup = tempo na %s ÷ tempo com a mudança (> 1 é mais rápido). IPC médio na %s: %s.'
            % (origem, origem, fmt(ref_ipc, 3)), '',
            tabela(['mudança'] + ['speedup %s' % p.nome for p in programas] + ['speedup médio (geom.)', 'IPC médio'], linhas),
            '', 'Ganhos de mudanças diferentes não se somam: confiram a fixa escolhida rodando '
            '`scripts/simular.sh diagnostico --de fixa`. E pesem o custo: no gem5, uma cache maior '
            'não fica mais lenta, no hardware real fica.', '']

    md = secao_avisos_saida(todos) + md
    relatorio = '\n'.join(md)
    with open(os.path.join(saida, 'relatorio.md'), 'w') as f:
        f.write(relatorio)
    escrever_csv(os.path.join(saida, 'tabela.csv'), meta, todos)
    print('\n' + relatorio)
    print('Arquivos: %s/ (relatorio.md, tabela.csv%s)'
          % (os.path.relpath(saida, RAIZ), ', parametro<N>.csv' if params else ''))


def main():
    ap = argparse.ArgumentParser(prog='scripts/simular.sh', description=__doc__.strip().split('\n\n')[0],
                                 epilog=AJUDA, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('modo', choices=['diagnostico', 'explorar', 'campanha'])
    ap.add_argument('-p', action='append', default=[], metavar='"CHAVE=v1,v2,..."',
                    help='parâmetro a variar (repita o -p para cada um)')
    ap.add_argument('--de', choices=['base', 'fixa'], default='base',
                    help='configuração de partida para diagnostico/explorar (campanha usa sempre a fixa)')
    ap.add_argument('--fixa', default=os.path.join(CONFIGS, 'fixa.txt'),
                    help='arquivo com as mudanças da fixa (padrão: configs/fixa.txt)')
    ap.add_argument('--programas', default=os.path.join(RAIZ, 'scripts', 'programas.txt'),
                    help='lista de programas (padrão: scripts/programas.txt)')
    ap.add_argument('--saida', default=None,
                    help='pasta do relatório dentro de resultados/ (padrão: o nome do modo)')
    ap.add_argument('-j', '--jobs', type=int, default=os.cpu_count() or 1,
                    help='simulações em paralelo (padrão: nº de CPUs = %(default)s)')
    ap.add_argument('--refazer', action='store_true', help='simula de novo mesmo o que já existe')
    ap.add_argument('-n', '--so-mostrar', action='store_true',
                    help='só monta as configurações e lista o que seria simulado')
    args = ap.parse_args()
    try:
        executar(args)
    except ErroUso as e:
        print('ERRO: %s' % e, file=sys.stderr)
        sys.exit(2)


if __name__ == '__main__':
    main()
