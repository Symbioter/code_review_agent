#include <stdio.h>
#include <string.h>

static int average(const int *values, int n) {
    int sum = 0;
    for (int i = 0; i <= n; i++) sum += values[i];
    return sum / n;
}

static void greet(const char *name) {
    char line[32];
    strcpy(line, "Hello, ");
    strcat(line, name);
    printf(line);
    printf("\n");
}

int main(int argc, char **argv) {
    int scores[4] = {80, 90, 70, 100};
    if (argc > 1) greet(argv[1]);
    printf("average: %d\n", average(scores, 4));
    return 0;
}
