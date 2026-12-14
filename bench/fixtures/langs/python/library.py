class Book:
    def __init__(self, title, author, year):
        self.title = title
        self.author = author
        self.year = year

    def describe(self):
        return f"{self.title} ({self.author}, {self.year})"


class Library:
    def __init__(self):
        self.books = []

    def add(self, book):
        self.books.append(book)

    def find_by_author(self, author):
        return [b for b in self.books if b.author == author]

    def sorted_by(self, key):
        return sorted(self.books, key=key)


def by_year(book):
    return book.year


def main():
    lib = Library()
    lib.add(Book("Мастер и Маргарита", "Булгаков", 1967))
    lib.add(Book("Белая гвардия", "Булгаков", 1925))
    for b in lib.find_by_author("Булгаков"):
        print(b.describe())
    for b in lib.sorted_by(by_year):
        print(b.describe())


if __name__ == "__main__":
    main()
