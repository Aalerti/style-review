struct Book {
    let title: String
    let author: String
    let year: Int

    func describe() -> String {
        return "\(title) (\(author), \(year))"
    }
}

class Library {
    private var books: [Book] = []

    func add(_ book: Book) {
        books.append(book)
    }

    func findByAuthor(_ author: String) -> [Book] {
        return books.filter { $0.author == author }
    }

    func sortedBy(_ less: (Book, Book) -> Bool) -> [Book] {
        return books.sorted(by: less)
    }
}

func byYear(_ a: Book, _ b: Book) -> Bool {
    return a.year < b.year
}

let lib = Library()
lib.add(Book(title: "Мастер и Маргарита", author: "Булгаков", year: 1967))
lib.add(Book(title: "Белая гвардия", author: "Булгаков", year: 1925))
for b in lib.findByAuthor("Булгаков") {
    print(b.describe())
}
for b in lib.sortedBy(byYear) {
    print(b.describe())
}
