package main

import (
	"fmt"
	"sort"
)

type Book struct {
	Title  string
	Author string
	Year   int
}

func (b Book) Describe() string {
	return fmt.Sprintf("%s (%s, %d)", b.Title, b.Author, b.Year)
}

type Library struct {
	books []Book
}

func (l *Library) Add(b Book) {
	l.books = append(l.books, b)
}

func (l *Library) FindByAuthor(author string) []Book {
	var result []Book
	for _, b := range l.books {
		if b.Author == author {
			result = append(result, b)
		}
	}
	return result
}

func (l *Library) SortedBy(less func(a, b Book) bool) []Book {
	sorted := append([]Book(nil), l.books...)
	sort.Slice(sorted, func(i, j int) bool { return less(sorted[i], sorted[j]) })
	return sorted
}

func byYear(a, b Book) bool {
	return a.Year < b.Year
}

func main() {
	lib := &Library{}
	lib.Add(Book{"Мастер и Маргарита", "Булгаков", 1967})
	lib.Add(Book{"Белая гвардия", "Булгаков", 1925})
	for _, b := range lib.FindByAuthor("Булгаков") {
		fmt.Println(b.Describe())
	}
	for _, b := range lib.SortedBy(byYear) {
		fmt.Println(b.Describe())
	}
}
