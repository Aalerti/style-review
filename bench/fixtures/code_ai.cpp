/**
 * @file main.cpp
 * @brief Robust matrix sum calculator.
 */
#include <iostream>
#include <fstream>
#include <vector>
#include <stdexcept>
#include <memory>

namespace matrix {

/// @brief Error codes for matrix operations.
enum class Status { Ok, FileError, ParseError };

/**
 * @class MatrixManager
 * @brief Manages loading and summing matrices.
 */
class MatrixManager {
public:
    explicit MatrixManager(std::string path) : path_(std::move(path)) {}

    /// @brief Load the matrix from file.
    [[nodiscard]] Status load() noexcept {
        try {
            // Step 1: Open the file
            std::ifstream in(path_);
            if (!in) return Status::FileError;
            // Step 2: Read numbers
            long long x;
            while (in >> x) data_.push_back(x);
            return Status::Ok;
        } catch (const std::exception& e) {
            std::cerr << "Error: " << e.what() << std::endl;
            return Status::ParseError;
        }
    }

    // Calculate the total sum
    [[nodiscard]] long long total() const noexcept {
        long long s = 0;
        for (auto v : data_) s += v;
        return s;
    }

private:
    std::string path_;
    std::vector<long long> data_;
};

} // namespace matrix

int main(int argc, char** argv) {
    if (argc < 2) { std::cerr << "Usage: " << argv[0] << " <file>\n"; return 1; }
    auto mgr = std::make_unique<matrix::MatrixManager>(argv[1]);
    if (mgr->load() != matrix::Status::Ok) { std::cerr << "❌ Failed\n"; return 1; }
    std::cout << "✅ Sum: " << mgr->total() << std::endl;
    return 0;
}
