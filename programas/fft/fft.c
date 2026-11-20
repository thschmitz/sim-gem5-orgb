/*
 * Uso:  ./fft N [repeticoes]
 *         N           número de pontos (potência de 2, de 16 a 1048576). Padrão: 4096
 *         repeticoes  quantas vezes a FFT é calculada. Padrão: 50
 *
 * Compilar (na VM):  gcc -O2 -static fft.c -o fft -lm
 *
 * A IDEIA DA FFT
 *
 * A DFT calcula, para cada frequência k:  X[k] = soma de x[t] * e^(-2*pi*i*k*t/N)
 * Feita direto, são N frequências vezes N amostras = N^2 multiplicações.
 *
 * O truque: separar as amostras em pares (x0, x2, x4...) e ímpares (x1, x3, x5...).
 * A DFT de N pontos sai das DFTs dessas duas metades, que têm N/2 pontos cada:
 *
 *     X[k]       = E[k] + w^k * O[k]
 *     X[k + N/2] = E[k] - w^k * O[k]
 *
 *     E = DFT dos pares, O = DFT dos ímpares, w = e^(-2*pi*i/N), k = 0 .. N/2-1
 *
 * Repetindo a separação até sobrar 1 ponto, são log2(N) níveis de N contas cada:
 * N*log2(N) no total. Para N = 4096: ~49 mil em vez de ~16 milhões.
 *
 * VERSÃO ITERATIVA (Cooley-Tukey radix-2, in-place)
 *
 * Em vez de recursão, a FFT é feita de baixo para cima, num único vetor:
 *
 *   1. Permutação bit-reversa: separar pares e ímpares repetidamente equivale
 *      a colocar a amostra t na posição "t com os bits invertidos"
 *      (N = 8: posição 1 = 001 -> 100 = 4). Depois disso, cada DFT de 1 ponto
 *      já está no lugar certo.
 *   2. log2(N) estágios. No estágio de tamanho m (m = 2, 4, 8 ... N), cada bloco
 *      de m pontos junta duas DFTs de m/2 com "borboletas":
 *
 *          a = X[i],  b = w * X[i + m/2]
 *          X[i] = a + b,  X[i + m/2] = a - b
 *
 * Os dois elementos de uma borboleta estão a m/2 posições de distância: o passo
 * de acesso à memória dobra a cada estágio. E o twiddle w é lido da tabela com
 * passo N/m: no primeiro estágio sempre o mesmo, no último a tabela inteira.
 *
 * O que é calculado UMA vez, fora das repetições (como faz a FFTW): a tabela de
 * twiddles (sin/cos são caros) e a tabela da permutação bit-reversa.
 *
 * MEMÓRIA (working set), com 16 bytes por complexo:
 *   sinal 16N + X 16N + twiddles 8N + tabela bit-reversa 4N = 44N bytes
 *   N = 4096: 176 KB. No laço das borboletas só X e os twiddles: 24N = 96 KB.
 */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>

/* Complexo como par de doubles. A multiplicação é escrita à mão: o tipo
 * "double complex" do C faz uma checagem de NaN a cada multiplicação (e pode
 * chamar __muldc3), o que poluiria o mix de instruções da FFT. */
typedef struct {
    double re, im;
} complexo;


/* FFT in-place de X (n pontos). Usa as tabelas pré-calculadas:
 *   rev[t]     posição de t com os bits invertidos
 *   tw[k]      e^(-2*pi*i*k/n), k = 0 .. n/2-1                          */
void fft(const complexo sinal[], complexo X[], int n,
         const int rev[], const complexo tw[])
{
    /* 1. Copia a entrada já na ordem bit-reversa */
    for (int t = 0; t < n; t++)
        X[rev[t]] = sinal[t];

    /* 2. Estágios: m = tamanho das DFTs que estão sendo formadas */
    for (int m = 2; m <= n; m *= 2) {
        int meio = m / 2;
        int passo_tw = n / m;                       /* w_m^j = tw[j * n/m]  */
        for (int bloco = 0; bloco < n; bloco += m) {
            for (int j = 0; j < meio; j++) {
                complexo w = tw[j * passo_tw];
                complexo a = X[bloco + j];
                complexo x = X[bloco + j + meio];

                complexo b;                         /* b = w * x            */
                b.re = w.re * x.re - w.im * x.im;
                b.im = w.re * x.im + w.im * x.re;

                X[bloco + j].re        = a.re + b.re;
                X[bloco + j].im        = a.im + b.im;
                X[bloco + j + meio].re = a.re - b.re;
                X[bloco + j + meio].im = a.im - b.im;
            }
        }
    }
}


int main(int argc, char *argv[])
{
    /* Tamanho e repetições vêm da linha de comando: assim dá para ajustar
     * o tempo de simulação sem recompilar. */
    int n = 4096;
    int repeticoes = 50;
    if (argc > 1)
        n = atoi(argv[1]);
    if (argc > 2)
        repeticoes = atoi(argv[2]);

    /* n & (n - 1) só dá 0 para potências de 2 (ex.: 8 & 7 = 1000 & 0111 = 0). */
    if (n < 16 || n > (1 << 20) || (n & (n - 1)) != 0 || repeticoes < 1) {
        printf("uso: %s N [repeticoes]   (N potência de 2, de 16 a 1048576)\n", argv[0]);
        return 1;
    }

    complexo *sinal = malloc(n * sizeof(complexo));         /* entrada  */
    complexo *X     = malloc(n * sizeof(complexo));         /* espectro */
    complexo *tw    = malloc((n / 2) * sizeof(complexo));   /* twiddles */
    int      *rev   = malloc(n * sizeof(int));              /* bit-reversa */
    if (sinal == NULL || X == NULL || tw == NULL || rev == NULL) {
        printf("sem memória\n");
        return 1;
    }

    /* Tabelas calculadas uma vez só */
    int bits = 0;
    while ((1 << bits) < n)
        bits++;
    for (int t = 0; t < n; t++) {
        int r = 0;
        for (int b = 0; b < bits; b++)
            if (t & (1 << b))
                r |= 1 << (bits - 1 - b);
        rev[t] = r;
    }
    for (int k = 0; k < n / 2; k++) {
        tw[k].re =  cos(2 * M_PI * k / n);
        tw[k].im = -sin(2 * M_PI * k / n);
    }

    /* Sinal de teste: duas senoides em frequências conhecidas + ruído.
     * O "bin k" é a senoide que dá exatamente k voltas dentro das N amostras.
     * Com frequências em bins inteiros, cada senoide vira um pico em um só bin. */
    int f1 = n / 16;    /* amplitude 1.0 */
    int f2 = n / 5;     /* amplitude 0.5 */
    srand(42);          /* semente fixa: o ruído é sempre o mesmo, no PC e no gem5 */
    for (int t = 0; t < n; t++) {
        double ruido = 0.2 * (2.0 * rand() / RAND_MAX - 1.0);    /* entre -0.2 e 0.2 */
        sinal[t].re = 1.0 * cos(2 * M_PI * f1 * t / n)
                    + 0.5 * sin(2 * M_PI * f2 * t / n)
                    + ruido;
        sinal[t].im = 0;
    }

    /* Uma FFT só termina rápido demais para medir bem no simulador, então
     * repetimos. A fft lê o sinal (sem alterar) e reescreve X do zero. */
    for (int r = 0; r < repeticoes; r++)
        fft(sinal, X, n, rev, tw);

    /* VALIDAÇÃO 1: os picos têm que estar onde colocamos as senoides.
     * Uma senoide de amplitude A em um bin exato dá |X[k]| = A * N / 2, então
     * a amplitude é 2 * |X[k]| / N. Só olhamos até N/2 porque, para um sinal
     * real, a segunda metade do espectro é o espelho da primeira. */
    printf("FFT de N=%d pontos, %d repeticoes\n", n, repeticoes);
    printf("esperado: bin %d (amplitude 1.00) e bin %d (amplitude 0.50)\n", f1, f2);
    for (int k = 0; k <= n / 2; k++) {
        double amplitude = 2 * sqrt(X[k].re * X[k].re + X[k].im * X[k].im) / n;
        if (amplitude > 0.25)       /* o ruído fica bem abaixo disso */
            printf("pico:     bin %d (amplitude %.2f)\n", k, amplitude);
    }

    /* VALIDAÇÃO 2: teorema de Parseval. A energia é a mesma medida no tempo
     * ou na frequência: soma |x[t]|^2 = (1/N) * soma |X[k]|^2 */
    double energia_tempo = 0, energia_freq = 0;
    for (int i = 0; i < n; i++) {
        energia_tempo += sinal[i].re * sinal[i].re + sinal[i].im * sinal[i].im;
        energia_freq  += X[i].re * X[i].re + X[i].im * X[i].im;
    }
    energia_freq = energia_freq / n;
    printf("Parseval: tempo = %.6f   frequencia = %.6f\n", energia_tempo, energia_freq);

    free(sinal);
    free(X);
    free(tw);
    free(rev);
    return 0;
}
