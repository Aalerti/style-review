#include "library.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void library_add(Library* lib, const char* title, const char* author, int year)
{
    Book* b = &lib->items[lib->count++];
    strncpy(b->title, title, sizeof(b->title) - 1);
    strncpy(b->author, author, sizeof(b->author) - 1);
    b->year = year;
}

int library_find_by_author(const Library* lib, const char* author, Book* out)
{
    int found = 0;
    for (int i = 0; i < lib->count; i++) {
        if (strcmp(lib->items[i].author, author) == 0) {
            out[found++] = lib->items[i];
        }
    }
    return found;
}

void library_sort(Library* lib, int (*compare)(const void*, const void*))
{
    qsort(lib->items, lib->count, sizeof(Book), compare);
}

void book_print(const Book* b)
{
    printf("%s (%s, %d)\n", b->title, b->author, b->year);
}
