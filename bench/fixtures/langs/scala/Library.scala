case class Book(title: String, author: String, year: Int) {
  def describe: String = s"$title ($author, $year)"
}

class Library {
  private var books: List[Book] = Nil

  def add(book: Book): Unit = {
    books = books :+ book
  }

  def findByAuthor(author: String): List[Book] = {
    books.filter(_.author == author)
  }

  def sortedBy(key: Book => Int): List[Book] = {
    books.sortBy(key)
  }
}

object Main {
  def byYear(book: Book): Int = book.year

  def main(args: Array[String]): Unit = {
    val lib = new Library
    lib.add(Book("Мастер и Маргарита", "Булгаков", 1967))
    lib.add(Book("Белая гвардия", "Булгаков", 1925))
    lib.findByAuthor("Булгаков").foreach(b => println(b.describe))
    lib.sortedBy(byYear).foreach(b => println(b.describe))
  }
}
