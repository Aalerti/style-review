<?php

class Book
{
    public function __construct(
        public string $title,
        public string $author,
        public int $year
    ) {
    }

    public function describe(): string
    {
        return "{$this->title} ({$this->author}, {$this->year})";
    }
}

class Library
{
    private array $books = [];

    public function add(Book $book): void
    {
        $this->books[] = $book;
    }

    public function findByAuthor(string $author): array
    {
        return array_filter($this->books, fn($b) => $b->author === $author);
    }

    public function sortedBy(callable $compare): array
    {
        $copy = $this->books;
        usort($copy, $compare);
        return $copy;
    }
}

function byYear(Book $a, Book $b): int
{
    return $a->year <=> $b->year;
}

$lib = new Library();
$lib->add(new Book("Мастер и Маргарита", "Булгаков", 1967));
$lib->add(new Book("Белая гвардия", "Булгаков", 1925));
foreach ($lib->findByAuthor("Булгаков") as $b) {
    echo $b->describe() . "\n";
}
foreach ($lib->sortedBy('byYear') as $b) {
    echo $b->describe() . "\n";
}
