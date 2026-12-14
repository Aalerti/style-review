data class Book(val title: String, val author: String, val year: Int) {
    fun describe(): String = "$title ($author, $year)"
}

class Library {
    private val books = mutableListOf<Book>()

    fun add(book: Book) {
        books.add(book)
    }

    fun findByAuthor(author: String): List<Book> {
        return books.filter { it.author == author }
    }

    fun sortedBy(selector: (Book) -> Int): List<Book> {
        return books.sortedBy(selector)
    }
}

fun byYear(book: Book): Int = book.year

fun main() {
    val lib = Library()
    lib.add(Book("Мастер и Маргарита", "Булгаков", 1967))
    lib.add(Book("Белая гвардия", "Булгаков", 1925))
    for (b in lib.findByAuthor("Булгаков")) {
        println(b.describe())
    }
    for (b in lib.sortedBy(::byYear)) {
        println(b.describe())
    }
}
