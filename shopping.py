"""The family shopping list, kept on the Mac in shopping.txt (one item per line)."""
import os

FILE = os.path.join(os.path.dirname(__file__), "shopping.txt")


def items():
    if not os.path.exists(FILE):
        return []
    with open(FILE) as f:
        return [line.strip() for line in f if line.strip()]


def add(new):
    have = items()
    with open(FILE, "a") as f:
        for item in new:
            item = str(item).strip()
            if item and item not in have:
                f.write(item + "\n")
                have.append(item)


def remove(item):
    rest = [x for x in items() if x != item]
    clear()
    add(rest)


def clear():
    if os.path.exists(FILE):
        os.remove(FILE)


def prompt():
    have = items()
    return "רשימת הקניות עכשיו: " + (", ".join(have) if have else "ריקה")


if __name__ == "__main__":
    FILE = os.path.join(os.path.dirname(__file__), ".shopping_selfcheck.txt")
    clear(); add(["חלב", "טחינה", "חלב", " "]); add(["ביצים"])
    assert items() == ["חלב", "טחינה", "ביצים"], items()
    remove("טחינה"); assert items() == ["חלב", "ביצים"], items()
    clear(); assert items() == []
    print("shopping self-check ok")
