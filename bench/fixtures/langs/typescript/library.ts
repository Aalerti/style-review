export class Book {
  constructor(public title: string, public author: string, public year: number) {}

  describe(): string {
    return `${this.title} (${this.author}, ${this.year})`;
  }
}

export class Library {
  private books: Book[] = [];

  add(book: Book): void {
    this.books.push(book);
  }

  findByAuthor(author: string): Book[] {
    return this.books.filter((b) => b.author === author);
  }

  sortedBy(compare: (a: Book, b: Book) => number): Book[] {
    return [...this.books].sort(compare);
  }
}

export function byYear(a: Book, b: Book): number {
  return a.year - b.year;
}

function main(): void {
  const lib = new Library();
  lib.add(new Book("Мастер и Маргарита", "Булгаков", 1967));
  lib.add(new Book("Белая гвардия", "Булгаков", 1925));
  lib.findByAuthor("Булгаков").forEach((b) => console.log(b.describe()));
  lib.sortedBy(byYear).forEach((b) => console.log(b.describe()));
}

main();
