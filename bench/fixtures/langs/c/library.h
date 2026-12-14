#pragma once

typedef struct {
    char title[64];
    char author[64];
    int year;
} Book;

typedef struct {
    Book items[16];
    int count;
} Library;

void library_add(Library* lib, const char* title, const char* author, int year);
int library_find_by_author(const Library* lib, const char* author, Book* out);
void library_sort(Library* lib, int (*compare)(const void*, const void*));
void book_print(const Book* b);
