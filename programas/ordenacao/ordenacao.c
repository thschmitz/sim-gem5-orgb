/*
 * Uso:  ./ordenacao N [entrada] [particao]
 *         N         tamanho do vetor de inteiros (padrão: 100000)
 *         entrada   aleatorio | ordenado | quase | periodoP   (padrão: aleatorio)
 *                   quase = ordenado, com 1% dos elementos trocados de lugar ao acaso
 *                   periodoP = P sequências crescentes intercaladas num padrão fixo
 *                   que se repete a cada P elementos (ex.: periodo64)
 *         particao  desvio | semdesvio              (padrão: desvio)
 *
 * Compilar (na VM):  gcc -O2 -static ordenacao.c -o ordenacao
 *
 * O QUE ESTE PROGRAMA TESTA
 *
 * O quicksort escolhe um pivô e separa o vetor em "menores que o pivô" e
 * "maiores ou iguais". Para isso, compara cada elemento com o pivô:
 *
 *     if (v[j] < pivo) ...
 *
 * Esse if é um desvio que depende do DADO. Com entrada aleatória, cada
 * comparação é um cara ou coroa: o preditor de desvios erra perto de metade
 * das vezes, e cada erro joga fora as instruções que o pipeline já tinha
 * buscado. Com entrada ordenada, o resultado da comparação vem em longas
 * sequências iguais e o preditor quase não erra. O número de instruções é
 * parecido nos dois casos; o que muda é a taxa de erro do preditor e o IPC.
 *
 * Com a entrada periodoP o if não é aleatório: o resultado da comparação
 * repete um padrão de período P (e P/2, P/4... nos níveis seguintes da
 * recursão). Cada preditor só aprende padrões que cabem no histórico que ele
 * guarda, então a entrada separa os preditores pelo tamanho do histórico.
 *
 * A partição "semdesvio" (branchless) troca o if por uma conta: o resultado
 * da comparação (0 ou 1) é somado ao índice. Executa mais instruções, mas
 * não tem desvio para errar. Qual das duas termina antes?
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Gerador pseudoaleatório (LCG): a entrada é sempre a mesma, no PC e no gem5 */
static unsigned int semente = 12345u;
static unsigned int lcg(void)
{
    semente = semente * 1103515245u + 12345u;
    return semente >> 1;            /* 31 bits */
}

static void troca(int *a, int *b)
{
    int t = *a;
    *a = *b;
    *b = t;
}

/* Mediana de 3: põe o pivô em v[fim]. Evita o pior caso O(N^2) do pivô fixo
 * em vetores já ordenados. */
static void escolher_pivo(int v[], int ini, int fim)
{
    int meio = ini + (fim - ini) / 2;
    if (v[meio] < v[ini]) troca(&v[meio], &v[ini]);
    if (v[fim]  < v[ini]) troca(&v[fim],  &v[ini]);
    if (v[meio] < v[fim]) troca(&v[meio], &v[fim]);    /* agora v[fim] é a mediana */
}

/* Partição de Lomuto COM desvio: o if depende do dado. */
static int particao_desvio(int v[], int ini, int fim)
{
    int pivo = v[fim];
    int i = ini;
    for (int j = ini; j < fim; j++) {
        if (v[j] < pivo) {          /* <- o desvio difícil de prever */
            troca(&v[i], &v[j]);
            i++;
        }
    }
    troca(&v[i], &v[fim]);
    return i;
}

/* Partição de Lomuto SEM desvio: sempre troca, e só avança i se v[j] < pivo.
 * Funciona porque v[i..j-1] são todos >= pivo: se v[j] não for menor, a troca
 * só embaralha elementos do lado dos "maiores", que não precisa estar em ordem. */
static int particao_semdesvio(int v[], int ini, int fim)
{
    int pivo = v[fim];
    int i = ini;
    for (int j = ini; j < fim; j++) {
        int x = v[j];
        int menor = x < pivo;       /* 0 ou 1: vira uma instrução setl, sem desvio */
        v[j] = v[i];
        v[i] = x;
        i += menor;
    }
    troca(&v[i], &v[fim]);
    return i;
}

static int (*particao)(int[], int, int) = particao_desvio;

/* Recursão só na parte menor e laço na maior: a pilha fica com no máximo
 * log2(N) chamadas, mesmo no pior caso. */
static void quicksort(int v[], int ini, int fim)
{
    while (ini < fim) {
        escolher_pivo(v, ini, fim);
        int p = particao(v, ini, fim);
        if (p - ini < fim - p) {
            quicksort(v, ini, p - 1);
            ini = p + 1;
        } else {
            quicksort(v, p + 1, fim);
            fim = p - 1;
        }
    }
}

int main(int argc, char *argv[])
{
    int n = 100000;
    int periodo = 0;
    const char *entrada = "aleatorio";
    const char *nome_particao = "desvio";
    if (argc > 1) n = atoi(argv[1]);
    if (argc > 2) entrada = argv[2];
    if (argc > 3) nome_particao = argv[3];
    if (strncmp(entrada, "periodo", 7) == 0)
        periodo = atoi(entrada + 7);

    if (n < 2 ||
        (strcmp(entrada, "aleatorio") && strcmp(entrada, "ordenado") && strcmp(entrada, "quase") &&
         (periodo < 2 || periodo > 4096)) ||
        (strcmp(nome_particao, "desvio") && strcmp(nome_particao, "semdesvio"))) {
        printf("uso: %s N [aleatorio|ordenado|quase|periodoP] [desvio|semdesvio]\n", argv[0]);
        return 1;
    }
    if (strcmp(nome_particao, "semdesvio") == 0)
        particao = particao_semdesvio;

    int *v = malloc(n * sizeof(int));
    if (v == NULL) {
        printf("sem memória\n");
        return 1;
    }

    /* Gera a entrada */
    if (strcmp(entrada, "aleatorio") == 0) {
        for (int i = 0; i < n; i++)
            v[i] = (int)lcg();
    } else if (periodo > 0) {
        /* P "faixas" de valores numa ordem embaralhada (fixa) que se repete a
         * cada P posições; dentro de cada faixa os valores crescem com i.
         * Todos os valores são distintos: faixa * n + i. */
        int *faixa = malloc(periodo * sizeof(int));
        if (faixa == NULL) {
            printf("sem memória\n");
            return 1;
        }
        for (int k = 0; k < periodo; k++)
            faixa[k] = k;
        for (int k = periodo - 1; k > 0; k--)        /* Fisher-Yates com o LCG */
            troca(&faixa[k], &faixa[lcg() % (k + 1)]);
        for (int i = 0; i < n; i++)
            v[i] = faixa[i % periodo] * n + i;
        free(faixa);
    } else {
        for (int i = 0; i < n; i++)
            v[i] = 2 * i;                       /* crescente */
        if (strcmp(entrada, "quase") == 0)
            for (int k = 0; k < n / 100; k++)   /* 1% de trocas aleatórias */
                troca(&v[lcg() % n], &v[lcg() % n]);
    }

    /* Soma de verificação antes: a ordenação não pode perder nem criar valores */
    unsigned long long soma_antes = 0;
    for (int i = 0; i < n; i++)
        soma_antes += (unsigned)v[i];

#ifndef SO_PREPARO   /* -DSO_PREPARO: tudo menos a ordenação (mede o custo da preparação) */
    quicksort(v, 0, n - 1);
#endif

    /* VALIDAÇÃO: vetor em ordem, mesma soma, e um hash que depende da ordem
     * (tem que dar igual nas duas partições e no PC e no gem5) */
    int em_ordem = 1;
    unsigned long long soma_depois = 0, hash = 0;
    for (int i = 0; i < n; i++) {
        if (i > 0 && v[i - 1] > v[i])
            em_ordem = 0;
        soma_depois += (unsigned)v[i];
        hash = hash * 31 + (unsigned)v[i];
    }

    printf("quicksort de N=%d, entrada %s, particao %s\n", n, entrada, nome_particao);
    printf("em ordem: %s   soma confere: %s\n", em_ordem ? "sim" : "NAO",
           soma_antes == soma_depois ? "sim" : "NAO");
    printf("min=%d max=%d hash=%llu\n", v[0], v[n - 1], hash);

    free(v);
#ifdef SO_PREPARO
    return 0;   /* sem ordenar, "em ordem" dá NAO de propósito */
#else
    return !(em_ordem && soma_antes == soma_depois);
#endif
}
