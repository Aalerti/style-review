total = 0
with open("input.txt") as f:
    for line in f:
        for x in line.split():
            total += int(x)
print(total)
