#include "Library.h"

#include <algorithm>

Book::Book(std::string title, std::string author, int year)
    : Title(title), Author(author), Year(year)
{
}

std::string Book::getAuthor() const
{
    return Author;
}

int Book::getYear() const
{
    return Year;
}

std::string Book::describe() const
{
    return Title + " (" + Author + ", " + std::to_string(Year) + ")";
}

void Library::add(const Book& book)
{
    Books.push_back(book);
}

std::vector<Book> Library::findByAuthor(const std::string& author) const
{
    std::vector<Book> result;
    for (const Book& b : Books) {
        if (b.getAuthor() == author) {
            result.push_back(b);
        }
    }
    return result;
}

std::vector<Book> Library::sortedBy(bool (*less)(const Book&, const Book&)) const
{
    std::vector<Book> copy = Books;
    std::sort(copy.begin(), copy.end(), less);
    return copy;
}
