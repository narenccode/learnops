"""Fictional reference programs for the code-similarity calibration set (design 3.1, Q68).

Every program here was written for LearnOps as test data: invented, small and original (Apache-2.0, like the
repository). Each is a header and a list of blocks (functions or rules), so a generator can reorder the blocks.
`names` lists the identifiers a renamed copy changes; a test checks that each one occurs and that none is left
after renaming.
"""

from __future__ import annotations

from typing import Final, TypedDict


class Reference(TypedDict):
    ext: str
    header: str
    blocks: list[str]
    names: list[str]


REFERENCES: Final[dict[str, Reference]] = {
    "inventory": {
        "ext": "py",
        "header": "import json\n",
        "blocks": [
            "def add_item(stock, name, count, price):\n"
            "    if name in stock:\n"
            "        stock[name]['count'] += count\n"
            "    else:\n"
            "        stock[name] = {'count': count, 'price': price}\n"
            "    return stock\n",
            "def remove_item(stock, name, count):\n"
            "    if name not in stock or stock[name]['count'] < count:\n"
            "        raise ValueError('not enough stock')\n"
            "    stock[name]['count'] -= count\n"
            "    if stock[name]['count'] == 0:\n"
            "        del stock[name]\n"
            "    return stock\n",
            "def total_value(stock):\n"
            "    total = 0.0\n"
            "    for name, entry in stock.items():\n"
            "        total += entry['count'] * entry['price']\n"
            "    return round(total, 2)\n",
            "def low_stock(stock, limit):\n"
            "    return sorted(name for name, entry in stock.items() if entry['count'] < limit)\n",
        ],
        "names": [
            "add_item",
            "remove_item",
            "total_value",
            "low_stock",
            "stock",
            "name",
            "count",
            "price",
            "entry",
            "total",
            "limit",
        ],
    },
    "grades": {
        "ext": "py",
        "header": "import statistics\n",
        "blocks": [
            "def mean_score(scores):\n"
            "    if not scores:\n"
            "        return 0\n"
            "    return sum(scores) / len(scores)\n",
            "def median_score(scores):\n"
            "    ordered = sorted(scores)\n"
            "    middle = len(ordered) // 2\n"
            "    if len(ordered) % 2:\n"
            "        return ordered[middle]\n"
            "    return (ordered[middle - 1] + ordered[middle]) / 2\n",
            "def letter_grade(score):\n"
            "    for cutoff, letter in ((90, 'A'), (80, 'B'), (70, 'C'), (60, 'D')):\n"
            "        if score >= cutoff:\n"
            "            return letter\n"
            "    return 'F'\n",
            "def class_report(roster):\n"
            "    lines = []\n"
            "    for student, scores in sorted(roster.items()):\n"
            "        average = mean_score(scores)\n"
            "        lines.append(f'{student}: {average:.1f} {letter_grade(average)}')\n"
            "    return '\\n'.join(lines)\n",
        ],
        "names": [
            "mean_score",
            "median_score",
            "letter_grade",
            "class_report",
            "scores",
            "ordered",
            "middle",
            "score",
            "cutoff",
            "letter",
            "roster",
            "lines",
            "student",
            "average",
        ],
    },
    "words": {
        "ext": "py",
        "header": "import re\nfrom collections import Counter\n",
        "blocks": [
            "def clean_text(text):\n"
            "    text = text.lower()\n"
            "    return re.sub(r'[^a-z0-9\\s]', '', text)\n",
            "def word_counts(text):\n"
            "    words = clean_text(text).split()\n"
            "    return Counter(words)\n",
            "def top_words(text, how_many):\n"
            "    counts = word_counts(text)\n"
            "    return [word for word, _ in counts.most_common(how_many)]\n",
            "def longest_sentence(text):\n"
            "    best = ''\n"
            "    for sentence in text.split('.'):\n"
            "        if len(sentence.split()) > len(best.split()):\n"
            "            best = sentence.strip()\n"
            "    return best\n",
        ],
        "names": [
            "clean_text",
            "word_counts",
            "top_words",
            "longest_sentence",
            "text",
            "words",
            "how_many",
            "counts",
            "word",
            "best",
            "sentence",
        ],
    },
    "bank": {
        "ext": "py",
        "header": "from datetime import date\n",
        "blocks": [
            "class Account:\n"
            "    def __init__(self, owner, balance=0):\n"
            "        self.owner = owner\n"
            "        self.balance = balance\n"
            "        self.history = []\n",
            "def deposit(account, amount):\n"
            "    if amount <= 0:\n"
            "        raise ValueError('amount must be positive')\n"
            "    account.balance += amount\n"
            "    account.history.append((date.today(), 'deposit', amount))\n",
            "def withdraw(account, amount):\n"
            "    if amount > account.balance:\n"
            "        raise ValueError('insufficient funds')\n"
            "    account.balance -= amount\n"
            "    account.history.append((date.today(), 'withdraw', amount))\n",
            "def yearly_interest(account, rate):\n"
            "    gained = account.balance * rate / 100\n"
            "    account.balance += gained\n"
            "    return round(gained, 2)\n",
        ],
        "names": [
            "Account",
            "owner",
            "balance",
            "history",
            "account",
            "amount",
            "deposit",
            "withdraw",
            "yearly_interest",
            "rate",
            "gained",
        ],
    },
    "weather": {
        "ext": "py",
        "header": "",
        "blocks": [
            "def celsius_to_fahrenheit(degrees):\n" "    return degrees * 9 / 5 + 32\n",
            "def fahrenheit_to_celsius(degrees):\n"
            "    return (degrees - 32) * 5 / 9\n",
            "def average_week(readings):\n"
            "    days = len(readings)\n"
            "    return sum(readings) / days if days else None\n",
            "def hottest_day(readings, names):\n"
            "    peak = max(readings)\n"
            "    return names[readings.index(peak)], peak\n",
        ],
        "names": [
            "celsius_to_fahrenheit",
            "fahrenheit_to_celsius",
            "average_week",
            "hottest_day",
            "degrees",
            "readings",
            "days",
            "names",
            "peak",
        ],
    },
    "library": {
        "ext": "py",
        "header": "from datetime import date, timedelta\n",
        "blocks": [
            "def borrow_book(loans, title, member):\n"
            "    if title in loans:\n"
            "        return False\n"
            "    loans[title] = (member, date.today() + timedelta(days=14))\n"
            "    return True\n",
            "def return_book(loans, title):\n"
            "    entry = loans.pop(title, None)\n"
            "    return entry is not None\n",
            "def overdue_titles(loans, today):\n"
            "    return [title for title, (_, due) in loans.items() if due < today]\n",
            "def fine_for(due, today, daily=0.25):\n"
            "    late = (today - due).days\n"
            "    return max(0, late) * daily\n",
        ],
        "names": [
            "borrow_book",
            "return_book",
            "overdue_titles",
            "fine_for",
            "loans",
            "title",
            "member",
            "entry",
            "today",
            "due",
            "daily",
            "late",
        ],
    },
    "shapes": {
        "ext": "py",
        "header": "import math\n",
        "blocks": [
            "def rectangle_area(width, height):\n" "    return width * height\n",
            "def circle_area(radius):\n" "    return math.pi * radius ** 2\n",
            "def perimeter_of(sides):\n"
            "    total = 0\n"
            "    for side in sides:\n"
            "        total += side\n"
            "    return total\n",
            "def largest_shape(areas):\n"
            "    biggest = None\n"
            "    for label, value in areas.items():\n"
            "        if biggest is None or value > areas[biggest]:\n"
            "            biggest = label\n"
            "    return biggest\n",
        ],
        "names": [
            "rectangle_area",
            "circle_area",
            "perimeter_of",
            "largest_shape",
            "width",
            "height",
            "radius",
            "sides",
            "total",
            "side",
            "areas",
            "biggest",
            "label",
            "value",
        ],
    },
    "queue": {
        "ext": "py",
        "header": "from collections import deque\n",
        "blocks": [
            "def enqueue(line, customer, minute):\n"
            "    line.append((customer, minute))\n"
            "    return len(line)\n",
            "def serve_next(line, minute):\n"
            "    if not line:\n"
            "        return None\n"
            "    customer, arrived = line.popleft()\n"
            "    return customer, minute - arrived\n",
            "def average_wait(waits):\n"
            "    return round(sum(waits) / len(waits), 1) if waits else 0.0\n",
            "def busiest_minute(arrivals):\n"
            "    tally = {}\n"
            "    for minute in arrivals:\n"
            "        tally[minute] = tally.get(minute, 0) + 1\n"
            "    return max(tally, key=tally.get)\n",
        ],
        "names": [
            "enqueue",
            "serve_next",
            "average_wait",
            "busiest_minute",
            "line",
            "customer",
            "minute",
            "arrived",
            "waits",
            "arrivals",
            "tally",
        ],
    },
    "cart": {
        "ext": "js",
        "header": "",
        "blocks": [
            "function addToCart(cart, product, quantity) {\n"
            "  const existing = cart.find((line) => line.product === product);\n"
            "  if (existing) {\n"
            "    existing.quantity += quantity;\n"
            "  } else {\n"
            "    cart.push({ product, quantity });\n"
            "  }\n"
            "  return cart;\n"
            "}\n",
            "function cartTotal(cart, prices) {\n"
            "  let total = 0;\n"
            "  for (const line of cart) {\n"
            "    total += prices[line.product] * line.quantity;\n"
            "  }\n"
            "  return Math.round(total * 100) / 100;\n"
            "}\n",
            "function applyDiscount(total, percent) {\n"
            "  if (percent < 0 || percent > 100) {\n"
            "    throw new Error('bad discount');\n"
            "  }\n"
            "  return total - (total * percent) / 100;\n"
            "}\n",
        ],
        "names": [
            "addToCart",
            "cartTotal",
            "applyDiscount",
            "cart",
            "product",
            "quantity",
            "existing",
            "line",
            "prices",
            "total",
            "percent",
        ],
    },
    "todo": {
        "ext": "js",
        "header": "",
        "blocks": [
            "function createTask(tasks, label) {\n"
            "  const task = { id: tasks.length + 1, label, done: false };\n"
            "  tasks.push(task);\n"
            "  return task;\n"
            "}\n",
            "function finishTask(tasks, id) {\n"
            "  const found = tasks.find((item) => item.id === id);\n"
            "  if (!found) {\n"
            "    return false;\n"
            "  }\n"
            "  found.done = true;\n"
            "  return true;\n"
            "}\n",
            "function openTasks(tasks) {\n"
            "  return tasks.filter((item) => !item.done).map((item) => item.label);\n"
            "}\n",
        ],
        "names": [
            "createTask",
            "finishTask",
            "openTasks",
            "tasks",
            "label",
            "task",
            "found",
            "item",
        ],
    },
    "card": {
        "ext": "css",
        "header": "",
        "blocks": [
            ".pricing-card {\n  border: 1px solid #cccccc;\n  border-radius: 8px;\n  padding: 16px;\n  margin: 12px;\n}\n",
            ".pricing-title {\n  font-size: 20px;\n  font-weight: bold;\n  color: #223344;\n}\n",
            ".pricing-button {\n  background: #2266cc;\n  color: white;\n  padding: 8px 14px;\n  border: none;\n}\n",
        ],
        "names": ["pricing-card", "pricing-title", "pricing-button"],
    },
    "menu": {
        "ext": "css",
        "header": "",
        "blocks": [
            ".side-menu {\n  display: flex;\n  flex-direction: column;\n  width: 220px;\n  background: #f4f4f4;\n}\n",
            ".menu-entry {\n  padding: 10px 18px;\n  text-decoration: none;\n  color: #333333;\n}\n",
            ".menu-active {\n  font-weight: bold;\n  border-left: 4px solid #cc6600;\n}\n",
        ],
        "names": ["side-menu", "menu-entry", "menu-active"],
    },
}

# The shared starter file of the "boilerplate only" class: what a course hands every learner.
STARTER: Final = {
    "name": "starter.py",
    "text": (
        '"""Starter file for the week project. Fill in the TODO parts."""\n'
        "import argparse\n"
        "import logging\n"
        "\n"
        "logger = logging.getLogger(__name__)\n"
        "\n"
        "\n"
        "def parse_arguments():\n"
        "    parser = argparse.ArgumentParser(description='Week project')\n"
        "    parser.add_argument('--verbose', action='store_true')\n"
        "    parser.add_argument('--input', default='data.txt')\n"
        "    return parser.parse_args()\n"
        "\n"
        "\n"
        "def main():\n"
        "    options = parse_arguments()\n"
        "    logging.basicConfig(level=logging.DEBUG if options.verbose else logging.INFO)\n"
        "    logger.info('reading %s', options.input)\n"
        "    # TODO: your solution goes here\n"
        "\n"
        "\n"
        "if __name__ == '__main__':\n"
        "    main()\n"
    ),
}
