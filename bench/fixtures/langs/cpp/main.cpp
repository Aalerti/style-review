#include <iostream>

#include "Library.h"

bool byYear(const Book& a, const Book& b)
{
    return a.getYear() < b.getYear();
}

int main()
{
    Library lib;
    lib.add(Book("Мастер и Маргарита", "Булгаков", 1967));
    lib.add(Book("Белая гвардия", "Булгаков", 1925));
    for (const Book& b : lib.findByAuthor("Булгаков")) {
        std::cout << b.describe() << "\n";
    }
    for (const Book& b : lib.sortedBy(byYear)) {
        std::cout << b.describe() << "\n";
    }
}
