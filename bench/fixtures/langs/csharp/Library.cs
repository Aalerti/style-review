using System;
using System.Collections.Generic;
using System.Linq;

public class Book
{
    public string Title { get; }
    public string Author { get; }
    public int Year { get; }

    public Book(string title, string author, int year)
    {
        Title = title;
        Author = author;
        Year = year;
    }

    public string Describe()
    {
        return $"{Title} ({Author}, {Year})";
    }
}

public class Library
{
    private readonly List<Book> books = new List<Book>();

    public void Add(Book book)
    {
        books.Add(book);
    }

    public List<Book> FindByAuthor(string author)
    {
        return books.Where(b => b.Author == author).ToList();
    }

    public List<Book> SortedBy(Comparison<Book> compare)
    {
        var copy = new List<Book>(books);
        copy.Sort(compare);
        return copy;
    }

    public static int ByYear(Book a, Book b)
    {
        return a.Year.CompareTo(b.Year);
    }

    public static void Main()
    {
        var lib = new Library();
        lib.Add(new Book("Мастер и Маргарита", "Булгаков", 1967));
        lib.Add(new Book("Белая гвардия", "Булгаков", 1925));
        foreach (var b in lib.FindByAuthor("Булгаков"))
        {
            Console.WriteLine(b.Describe());
        }
        foreach (var b in lib.SortedBy(ByYear))
        {
            Console.WriteLine(b.Describe());
        }
    }
}
