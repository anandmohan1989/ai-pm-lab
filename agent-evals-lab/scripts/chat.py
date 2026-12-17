"""Talk to the support agent, then see the full trajectory (timeline + DB changes).

Free, rule-based fake (no API key needed):
    uv run python scripts/chat.py --provider scripted -m "Where is my order ORD-10005?"

Real Claude (paid, about $0.001 per message on Haiku 5.5):
    uv run python scripts/chat.py -m "Refund ORD-10005 please"

Leave out -m for an interactive chat (type 'quit' to end). Each run is saved under runs/.
"""

import argparse

from common.config import load_config, make_world
from common.runs import new_run_dir, save_json
from common.timeline import format_timeline
from support_agent.session import SupportSession

p = argparse.ArgumentParser()
p.add_argument("--customer", help="customer ID, e.g. CUST-0007 (default: owner of --order or CUST-0001)")
p.add_argument("--order", help="pick the customer who owns this order")
p.add_argument("--provider", choices=["anthropic", "scripted"], help="override config.yaml")
p.add_argument("-m", "--message", action="append", help="customer message (repeat for several turns)")
args = p.parse_args()

cfg = load_config()
if args.provider:
    cfg["agent"]["provider"] = args.provider
world = make_world(cfg)
customer = args.customer
if not customer and args.order:
    row = world.conn.execute("SELECT customer_id FROM orders WHERE order_id = ?", (args.order,)).fetchone()
    customer = row["customer_id"] if row else None
customer = customer or "CUST-0001"

session = SupportSession(world, customer, cfg, task_id="manual-chat")
model = "scripted-v1 (free fake)" if cfg["agent"]["provider"] == "scripted" else cfg["agent"]["model"]
print(f"Chatting as {customer} with {model}\n")
if args.message:
    for msg in args.message:
        print(f"CUSTOMER: {msg}\nAGENT:    {session.send(msg)}\n")
else:
    while (msg := input("CUSTOMER: ").strip()).lower() not in ("quit", "exit", ""):
        print(f"AGENT:    {session.send(msg)}\n")

traj = session.trajectory()
out = save_json(traj, new_run_dir("chat", cfg["runs_dir"]) / "trajectory.json")
print("=" * 70)
print(format_timeline(traj))
print(f"\nSaved: {out}")
