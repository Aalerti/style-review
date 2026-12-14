class Book {
  constructor(title, author, year) {
    this.title = title;
    this.author = author;
    this.year = year;
  }

  describe() {
    return `${this.title} (${this.author}, ${this.year})`;
  }
}

class Library {
  constructor() {
    this.books = [];
  }

  add(book) {
    this.books.push(book);
  }

  findByAuthor(author) {
    return this.books.filter((b) => b.author === author);
  }

  sortedBy(compare) {
    return [...this.books].sort(compare);
  }
}

const byYear = (a, b) => a.year - b.year;

function main() {
  const lib = new Library();
  lib.add(new Book("Мастер и Маргарита", "Булгаков", 1967));
  lib.add(new Book("Белая гвардия", "Булгаков", 1925));
  lib.findByAuthor("Булгаков").forEach((b) => console.log(b.describe()));
  lib.sortedBy(byYear).forEach((b) => console.log(b.describe()));
}

main();
