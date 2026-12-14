#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void copy_name(const char *src) {
    char buf[8];
    strcpy(buf, src);          /* buffer overflow */
    printf("%s\n", buf);
}

void read_line(void) {
    char line[16];
    gets(line);                /* unbounded read */
    printf(line);              /* format string */
}

void run(const char *cmd) {
    system(cmd);               /* command injection */
}

int main(int argc, char **argv) {
    char *p = malloc(10);
    if (argc > 1) {
        copy_name(argv[1]);
        run(argv[1]);
    }
    read_line();
    return 0;                  /* p is leaked */
}
