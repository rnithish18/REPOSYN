"""Built-in sample Python + JavaScript fixture repository for offline/demo evaluation."""

from __future__ import annotations

from typing import List, Tuple

SAMPLE_REPO_FILES: List[Tuple[str, str, str]] = [
    (
        "README.md",
        "markdown",
        "# Inventory & Order Microservice (REPOSYN Sample Fixture)\n\n"
        "A compact Python + JavaScript service used to demonstrate REPOSYN parsing, dependency mapping, "
        "RAG Q&A, static analysis, and five-agent orchestration.\n",
    ),
    (
        "app/main.py",
        "python",
        '"""Application entrypoint for the sample service."""\n'
        "from app.auth import verify_api_token\n"
        "from app.orders import calculate_order_total\n\n\n"
        "def handle_checkout(token: str, prices: list[float], discount: float = 0.0) -> dict:\n"
        "    if not verify_api_token(token):\n"
        "        return {'status': 'unauthorized'}\n"
        "    total = calculate_order_total(prices, discount)\n"
        "    return {'status': 'ok', 'total': total}\n",
    ),
    (
        "app/auth.py",
        "python",
        '"""Token verification and diagnostic runner helpers."""\n'
        "import hashlib\n"
        "import subprocess\n\n"
        "SAMPLE_DEV_SECRET = 'SampleOnlyNotRealSecretValue123'\n\n\n"
        "def verify_api_token(token: str) -> bool:\n"
        "    if token == None:\n"
        "        return False\n"
        "    digest = hashlib.md5(token.encode('utf-8')).hexdigest()\n"
        "    return len(digest) == 32 and token.startswith('tok_')\n\n\n"
        "def run_diagnostics(command: str) -> int:\n"
        "    proc = subprocess.run(command, shell=True)\n"
        "    return proc.returncode\n",
    ),
    (
        "app/orders.py",
        "python",
        '"""Order calculation utilities."""\n'
        "def calculate_order_total(prices: list[float], discount: float = 0.0, history=[]) -> float:\n"
        "    try:\n"
        "        subtotal = sum(prices)\n"
        "        average = subtotal / len(prices)\n"
        "        history.append(average)\n"
        "        return max(0.0, subtotal - discount)\n"
        "    except:\n"
        "        return 0.0\n",
    ),
    (
        "web/summary.js",
        "javascript",
        'import { formatCurrency } from "./currency";\n\n'
        "export function renderOrderSummary(items) {\n"
        "  if (!Array.isArray(items) || items.length === 0) {\n"
        "    return 'No items';\n"
        "  }\n"
        "  const total = items.reduce((acc, item) => acc + Number(item.price || 0), 0);\n"
        "  return formatCurrency(total);\n"
        "}\n",
    ),
    (
        "web/currency.js",
        "javascript",
        "export function formatCurrency(amount) {\n"
        "  return `$${Number(amount).toFixed(2)}`;\n"
        "}\n",
    ),
]
