struct Book {
    title: String,
    author: String,
    year: u32,
}

impl Book {
    fn new(title: &str, author: &str, year: u32) -> Self {
        Book { title: title.to_string(), author: author.to_string(), year }
    }

    fn describe(&self) -> String {
        format!("{} ({}, {})", self.title, self.author, self.year)
    }
}

struct Library {
    books: Vec<Book>,
}

impl Library {
    fn add(&mut self, book: Book) {
        self.books.push(book);
    }

    fn find_by_author(&self, author: &str) -> Vec<&Book> {
        self.books.iter().filter(|b| b.author == author).collect()
    }

    fn sorted_by(&self, key: fn(&Book) -> u32) -> Vec<&Book> {
        let mut sorted: Vec<&Book> = self.books.iter().collect();
        sorted.sort_by_key(|b| key(b));
        sorted
    }
}

fn by_year(book: &Book) -> u32 {
    book.year
}

fn main() {
    let mut lib = Library { books: Vec::new() };
    lib.add(Book::new("Мастер и Маргарита", "Булгаков", 1967));
    lib.add(Book::new("Белая гвардия", "Булгаков", 1925));
    for b in lib.find_by_author("Булгаков") {
        println!("{}", b.describe());
    }
    for b in lib.sorted_by(by_year) {
        println!("{}", b.describe());
    }
}
