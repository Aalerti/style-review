class Book
  attr_reader :title, :author, :year

  def initialize(title, author, year)
    @title = title
    @author = author
    @year = year
  end

  def describe
    "#{title} (#{author}, #{year})"
  end
end

class Library
  def initialize
    @books = []
  end

  def add(book)
    @books << book
  end

  def find_by_author(author)
    @books.select { |b| b.author == author }
  end

  def sorted_by(&key)
    @books.sort_by(&key)
  end
end

def by_year(book)
  book.year
end

lib = Library.new
lib.add(Book.new("Мастер и Маргарита", "Булгаков", 1967))
lib.add(Book.new("Белая гвардия", "Булгаков", 1925))
lib.find_by_author("Булгаков").each { |b| puts b.describe }
lib.sorted_by { |b| by_year(b) }.each { |b| puts b.describe }
