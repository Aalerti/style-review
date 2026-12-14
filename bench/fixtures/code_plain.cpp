#include <fstream>
#include <iostream>

int main() {
    std::ifstream in("input.txt");
    long long x, sum = 0;
    while (in >> x) sum += x;
    std::cout << sum << "\n";
}
