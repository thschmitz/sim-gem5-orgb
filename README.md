# Trabalho 2 - Organização de Computadores B (gem5)

Simulamos três programas no gem5 (a CPU fora de ordem da VM da disciplina) e medimos como o
IPC e o tempo de execução mudam quando se altera a largura do pipeline, o preditor de desvios
e o tamanho da cache L1 de dados. Os slides estão em `apresentacao/Trabalho2_OrgB.pptx`.

![Planejamento](docs/brainstorm.png)

## Programas

A ideia foi ter um programa para cada parte do processador. Assim dá para ver a mesma mudança
de hardware ajudar um programa e não fazer diferença em outro.

| Programa | Entrada | O que ele exige |
|---|---|---|
| FFT | 4096 pontos, 30 repetições | ponto flutuante (23% das operações) e ~96 kB de dados, mais que a L1D de 32 kB |
| Matmul | matrizes 160×160 de inteiros, ordem ijk | memória: percorre B por coluna, e essa coluna (~10 kB) conflita na cache |
| Ordenação | quicksort de 100 mil inteiros | controle: o `if` da partição depende do dado |

Na ordenação, com entrada aleatória o `if` vira cara ou coroa e todos os preditores erram mais
ou menos igual (~20%), então o gráfico do preditor ficava reto. Por isso usamos a entrada
`periodo6`: 6 sequências crescentes intercaladas, que fazem o `if` repetir um padrão que só um
preditor com histórico consegue aprender.

Os três geram a própria entrada (semente fixa) e imprimem uma soma de verificação. O script de
simulação confere se a saída no gem5 é igual à da execução nativa.

## Configuração fixa

Partimos da base da VM e mudamos quatro parâmetros nos pontos onde ela travava:

| Parâmetro | Base | Fixa | Por quê |
|---|---|---|---|
| `width` | 2 | 4 | com largura 2, nenhuma outra mudança fazia efeito |
| `SQEntries` | 12 | 24 | a store queue enchia na FFT e no matmul |
| `numPhysFloatRegs` | 96 | 144 | faltavam registradores de ponto flutuante na FFT |
| `numIQEntries` | 32 | 64 | a issue queue enchia com o pipeline mais largo |

Com isso o IPC subiu 36% na FFT, 25% no matmul e 9% na ordenação.

## Parâmetros variados

A partir da fixa, variamos um parâmetro por vez: um de computação, um de controle e um de memória.

1. **Largura do pipeline** (2, 3, 4, 6, 8). O IPC sobe até 3 e depois satura, e cada programa
   para por um motivo diferente: o matmul esbarra nas 2 ALUs, a FFT enche o ROB esperando a
   memória e a ordenação só busca mais instruções do caminho errado.
2. **Preditor de desvios** (Local, BiMode, Tournament, LTAGE). A ordenação ganha 27% de IPC do
   Local para o LTAGE (erro de 19% para 8%). FFT e matmul quase não mudam.
3. **Tamanho da L1D** (4 a 128 kB). Foi o que mais mexeu na média. O matmul cai 32% abaixo de
   32 kB, a FFT só acelera quando os 96 kB passam a caber (64 kB ou mais) e a ordenação fica
   plana, porque lê o vetor em sequência.

## Experimentos extras

Rodamos alguns testes a mais para confirmar as explicações dos gráficos:

- `var_largura_fu`: mais ALUs, portas de memória e registradores inteiros, para ver se o limite
  do matmul eram mesmo as ALUs (com 4 ALUs, 2 portas e 192 registradores: +32% de IPC).
- `var_ordenacao`: a ordenação com e sem desvio na partição (*branchless*), nos 4 preditores.
  Com o padrão da entrada, tirar o desvio deixa o código 16% mais lento.
- `var_matmul`: matmul com padding, na ordem ikj e blocada, variando a L1D, para separar
  conflito de falta de capacidade.
- `var_l1d_latencia`: L1D de 64 e 128 kB com latência maior. No gem5 uma cache maior não fica
  mais lenta, mas no hardware real fica.

## Como rodar

Na VM da disciplina, a partir da raiz do projeto:

```
gcc -O2 -static programas/fft/fft.c -o programas/fft/fft -lm
gcc -O2 -static -DN=160 -DORDER=0 programas/matmul/matmul.c -o programas/matmul/matmul
gcc -O2 -static programas/ordenacao/ordenacao.c -o programas/ordenacao/ordenacao

scripts/simular.sh campanha -p width=2,3,4,6,8 \
                            -p branchPred=LocalBP,BiModeBP,TournamentBP,LTAGE \
                            -p L1D.size=4kB,8kB,16kB,32kB,64kB,128kB

python3 scripts/graficos_slides.py
```

O `simular.sh` monta uma pasta em `configs/` para cada configuração (a `base` nunca é alterada,
e as mudanças da fixa ficam em `configs/fixa.txt`), roda as simulações em paralelo, só simula
de novo o que mudou e grava as métricas em `resultados/<pasta>/tabela.csv`. Os programas
simulados estão em `scripts/programas*.txt`. Para ver as opções: `scripts/simular.sh --help`.

## Pastas

- `programas/`: código dos três programas
- `configs/`: uma pasta por configuração do gem5
- `scripts/`: simulação e gráficos
- `resultados/`: tabelas das simulações e os gráficos dos slides
- `apresentacao/`: slides
- `docs/`: rascunho do planejamento (Excalidraw)
- `referencia/` e `exemplo/`: material da disciplina e trabalhos de semestres anteriores
