#pragma once

#include <string>
#include <vector>

class Book {
public:
    Book(std::string title, std::string author, int year);

    std::string getAuthor() const;
    int getYear() const;
    std::string describe() const;

private:
    std::string Title;
    std::string Author;
    int Year;
};

class Library {
public:
    void add(const Book& book);
    std::vector<Book> findByAuthor(const std::string& author) const;
    std::vector<Book> sortedBy(bool (*less)(const Book&, const Book&)) const;

private:
    std::vector<Book> Books;
};
