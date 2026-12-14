#include "library.h"

static int by_year(const void* a, const void* b)
{
    return ((const Book*)a)->year - ((const Book*)b)->year;
}

int main(void)
{
    Library lib = {0};
    Book found[16];
    library_add(&lib, "Мастер и Маргарита", "Булгаков", 1967);
    library_add(&lib, "Белая гвардия", "Булгаков", 1925);
    int n = library_find_by_author(&lib, "Булгаков", found);
    for (int i = 0; i < n; i++) {
        book_print(&found[i]);
    }
    library_sort(&lib, by_year);
    for (int i = 0; i < lib.count; i++) {
        book_print(&lib.items[i]);
    }
    return 0;
}
