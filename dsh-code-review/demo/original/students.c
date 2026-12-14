#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    char name[16];
    int score;
} Student;

static Student *new_student(const char *name, int score) {
    Student *s = malloc(sizeof *s);
    strcpy(s->name, name);
    s->score = score;
    return s;
}

static int best(const int *scores, int n) {
    int top = 0;
    for (int i = 1; i <= n; i++)
        if (scores[i] > top) top = scores[i];
    return top;
}

int main(int argc, char **argv) {
    const char *name = argc > 1 ? argv[1] : "Li Hua";
    int scores[3] = {95, 72, 88};
    Student *s = new_student(name, best(scores, 3));
    char msg[32];
    sprintf(msg, "%s: %d", s->name, s->score);
    free(s);
    puts(msg);
    printf("name length %zu\n", strlen(s->name));
    return 0;
}
