import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

class Book {
    private final String title;
    private final String author;
    private final int year;

    Book(String title, String author, int year) {
        this.title = title;
        this.author = author;
        this.year = year;
    }

    String getAuthor() {
        return author;
    }

    int getYear() {
        return year;
    }

    String describe() {
        return title + " (" + author + ", " + year + ")";
    }
}

public class Library {
    private final List<Book> books = new ArrayList<>();

    void add(Book book) {
        books.add(book);
    }

    List<Book> findByAuthor(String author) {
        List<Book> result = new ArrayList<>();
        for (Book b : books) {
            if (b.getAuthor().equals(author)) {
                result.add(b);
            }
        }
        return result;
    }

    List<Book> sortedBy(Comparator<Book> compare) {
        List<Book> copy = new ArrayList<>(books);
        copy.sort(compare);
        return copy;
    }

    static int byYear(Book a, Book b) {
        return Integer.compare(a.getYear(), b.getYear());
    }

    public static void main(String[] args) {
        Library lib = new Library();
        lib.add(new Book("Мастер и Маргарита", "Булгаков", 1967));
        lib.add(new Book("Белая гвардия", "Булгаков", 1925));
        for (Book b : lib.findByAuthor("Булгаков")) {
            System.out.println(b.describe());
        }
        for (Book b : lib.sortedBy(Library::byYear)) {
            System.out.println(b.describe());
        }
    }
}
