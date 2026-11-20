#include <stdio.h>

#ifndef N
#define N 64
#endif

#ifndef ORDER
#define ORDER 0
#endif

#ifndef BS
#define BS 16
#endif

/* PAD: elementos extras no fim de cada linha. Os laços continuam indo até N;
 * só muda o passo entre linhas (útil para separar conflito de capacidade na cache). */
#ifndef PAD
#define PAD 0
#endif

#ifdef USE_DOUBLE
typedef double elem_t;
#define FMT "%f"
#else
typedef int elem_t;
#define FMT "%d"
#endif

/* Matrizes globais: evita malloc e estouro de pilha */
static elem_t A[N][N + PAD];
static elem_t B[N][N + PAD];
static elem_t C[N][N + PAD];

/* Gerador pseudoaleatorio simples (LCG): resultado deterministico e sem depender da libc */
static unsigned int seed = 12345u;
static unsigned int lcg(void) {
    seed = seed * 1103515245u + 12345u;
    return (seed >> 16) & 0x7FFF;
}

// Inicializa as matrizes com valores aleatorios, gerados pelo pseudoaleatorio lcg
static void init(void) {
    int i, j;
    for (i = 0; i < N; i++) {
        for (j = 0; j < N; j++) {
            A[i][j] = (elem_t)(lcg() % 10);
            B[i][j] = (elem_t)(lcg() % 10);
            C[i][j] = 0;
        }
    }
}

#if ORDER == 0
/* ijk: acesso a B[k][j] salta N elementos a cada iteracao (stride grande) */
static void matmul(void)
{
    int i, j, k;
    for (i = 0; i < N; i++){
        for (j = 0; j < N; j++) {
            elem_t sum = 0;
            for (k = 0; k < N; k++)
                sum += A[i][k] * B[k][j];
            C[i][j] = sum;
        }
    }
}

#elif ORDER == 1
// ikj: acessos a B e C são sequenciais na linha (stride 1)
static void matmul(void) {
    int i,j,k;
    for(i=0; i<N;i++) {
        for(k=0;k<N;k++) {
            elem_t a = A[i][k];
            for(j=0;j<N;j++){
                C[i][j] += a * B[k][j];
            }
        }
    }
}

#elif ORDER == 2
// Blocado: trabalha em sub-blocos BS x BS que cabem na cache
static void matmul(void) {
    int ii, jj, kk, i,j ,k;
    for(ii=0;ii<N;ii +=BS){
        for(kk=0;kk<N;kk+=BS) {
            for(jj=0;jj<N;jj+=BS) {
                for(i=ii;i<ii + BS && i<N;i++) {
                    for(k=kk;k<kk+BS && k< N;k++) {
                        elem_t a = A[i][k];
                        for(j=jj;j<jj+BS && j<N;j++) {
                            C[i][j] += a * B[k][j];
                        }
                    }
                }
            }
        }
    }
}
#else
#error "ORDER deve ser 0, 1 ou 2"
#endif

int main(void) {
    int i, j;
    elem_t checksum = 0;

    init();
#ifndef SO_PREPARO   /* -DSO_PREPARO: tudo menos a multiplicação (mede o custo da preparação) */
    matmul();
#endif

    for(i = 0; i<N;i++){
        for(j=0;j<N;j++) {
            checksum += C[i][j];
        }
    }

    printf("matmul N=%d ORDER=%d\n", N, ORDER);
    printf("C[0][0]=" FMT "  C[N-1][N-1]=" FMT "\n", C[0][0], C[N - 1][N - 1]);
    printf("checksum=" FMT "\n", checksum);

    return 0;
}