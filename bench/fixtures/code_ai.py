#!/usr/bin/env python3
"""
Matrix Sum Calculator
A robust and comprehensive tool for computing matrix sums.
"""
import argparse
import logging
import sys
from dataclasses import dataclass
from typing import List, Optional

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class Matrix:
    """Represents a matrix."""
    data: List[List[int]]


class MatrixManager:
    """Manages matrix operations."""

    def __init__(self, path: str) -> None:
        self.path = path

    def load(self) -> Optional[Matrix]:
        """Load matrix from file."""
        try:
            # Step 1: Open the file
            with open(self.path) as f:
                # Step 2: Parse each line
                rows = [list(map(int, line.split())) for line in f if line.strip()]
            return Matrix(rows)
        except Exception as e:
            logger.error(f"Failed to load: {e}")
            return None

    def total(self, m: Matrix) -> int:
        """Calculate the total sum."""
        # Return the sum of all elements
        return sum(sum(r) for r in m.data)


def main() -> int:
    parser = argparse.ArgumentParser(description="Matrix sum")
    parser.add_argument("path")
    args = parser.parse_args()
    mgr = MatrixManager(args.path)
    m = mgr.load()
    if m is None:
        print("❌ Error: could not load matrix")
        return 1
    print(f"✅ Sum: {mgr.total(m)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
