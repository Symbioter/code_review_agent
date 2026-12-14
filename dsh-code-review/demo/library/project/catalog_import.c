/* Reads a catalogue file with one "title;author;copies" record per line and prints a summary.
 * Exit code 0 on success, 1 (with a message on stderr) if the file cannot be used. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define FIELD 64
#define LINE_MAX_LEN 256

typedef struct {
    char title[FIELD];
    char author[FIELD];
    int copies;
} Record;

typedef struct {
    Record *items;
    size_t count;
    size_t capacity;
} Catalog;

/* Copies a field if it fits, including the terminator. */
static int copy_field(char *dest, const char *src)
{
    size_t len = strlen(src);
    if (len == 0 || len >= FIELD)
        return 0;
    memcpy(dest, src, len + 1);
    return 1;
}

static int parse_record(char *line, Record *out)
{
    char *title = strtok(line, ";");
    char *author = strtok(NULL, ";");
    char *copies = strtok(NULL, ";\r\n");
    char *end;
    long value;

    if (!title || !author || !copies)
        return 0;
    value = strtol(copies, &end, 10);
    if (*end != '\0' || value < 0 || value > 1000)
        return 0;
    out->copies = (int)value;
    return copy_field(out->title, title) && copy_field(out->author, author);
}

static int append(Catalog *catalog, const Record *record)
{
    if (catalog->count == catalog->capacity) {
        size_t capacity = catalog->capacity ? catalog->capacity * 2 : 8;
        Record *items = realloc(catalog->items, capacity * sizeof *items);
        if (!items)
            return 0;
        catalog->items = items;
        catalog->capacity = capacity;
    }
    catalog->items[catalog->count++] = *record;
    return 1;
}

static int load(FILE *file, Catalog *catalog)
{
    char line[LINE_MAX_LEN];
    int number = 0;

    while (fgets(line, sizeof line, file)) {
        Record record;
        number++;
        if (line[0] == '#' || line[0] == '\n')
            continue;
        if ((!strchr(line, '\n') && !feof(file)) || !parse_record(line, &record)) {
            fprintf(stderr, "bad record on line %d\n", number);
            free(catalog->items);
            return 0;
        }
        if (!append(catalog, &record)) {
            fprintf(stderr, "out of memory on line %d\n", number);
            return 0;
        }
    }
    return 1;
}

static void summarize(const Catalog *catalog)
{
    int total = 0;
    for (size_t i = 0; i < catalog->count; i++) {
        const Record *r = &catalog->items[i];
        printf("%s by %s: %d\n", r->title, r->author, r->copies);
        total += r->copies;
    }
    printf("%zu titles, %d copies\n", catalog->count, total);
}

int main(int argc, char **argv)
{
    Catalog catalog = {NULL, 0, 0};
    FILE *file;
    int ok;

    if (argc != 2) {
        fprintf(stderr, "usage: %s FILE\n", argv[0]);
        return 1;
    }
    file = fopen(argv[1], "r");
    if (!file) {
        perror(argv[1]);
        return 1;
    }
    ok = load(file, &catalog);
    fclose(file);
    if (ok)
        summarize(&catalog);
    free(catalog.items);
    return ok ? 0 : 1;
}
