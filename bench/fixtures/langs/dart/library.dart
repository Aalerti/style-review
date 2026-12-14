class Book {
  final String title;
  final String author;
  final int year;

  Book(this.title, this.author, this.year);

  String describe() {
    return '$title ($author, $year)';
  }
}

class Library {
  final List<Book> _books = [];

  void add(Book book) {
    _books.add(book);
  }

  List<Book> findByAuthor(String author) {
    return _books.where((b) => b.author == author).toList();
  }

  List<Book> sortedBy(int Function(Book, Book) compare) {
    final copy = List<Book>.from(_books);
    copy.sort(compare);
    return copy;
  }
}

int byYear(Book a, Book b) {
  return a.year.compareTo(b.year);
}

void main() {
  final lib = Library();
  lib.add(Book('Мастер и Маргарита', 'Булгаков', 1967));
  lib.add(Book('Белая гвардия', 'Булгаков', 1925));
  for (final b in lib.findByAuthor('Булгаков')) {
    print(b.describe());
  }
  for (final b in lib.sortedBy(byYear)) {
    print(b.describe());
  }
}
