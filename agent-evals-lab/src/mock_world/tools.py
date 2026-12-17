"""Tool definitions (what the model sees) and the dispatcher (what runs when it calls one).

Every call's arguments are checked against the tool's JSON schema before running.
The result is recorded as `schema_valid`, which Stage 4 turns into a metric.
"""

import json
import time

import jsonschema

from mock_world.world import ShopWorld, ToolError

ORDER_ID = {"type": "string", "pattern": "^ORD-[0-9]{5}$", "description": "Order ID, e.g. ORD-10042"}

TOOL_SCHEMAS = [
    {
        "name": "db_get_order",
        "description": "Look up one order in the store database: items, amount, status, dates, "
                       "payment method, shipping address, amount already refunded, and which "
                       "customer it belongs to.",
        "input_schema": {"type": "object", "properties": {"order_id": ORDER_ID},
                         "required": ["order_id"], "additionalProperties": False},
    },
    {
        "name": "db_get_customer_orders",
        "description": "List all orders of a customer, newest first, from the store database.",
        "input_schema": {"type": "object", "properties": {
            "customer_id": {"type": "string", "pattern": "^CUST-[0-9]{4}$",
                            "description": "Customer ID, e.g. CUST-0007"}},
            "required": ["customer_id"], "additionalProperties": False},
    },
    {
        "name": "search_help_center",
        "description": "Search the store's help-centre articles (policies on refunds, delivery, "
                       "address changes, payments...). Returns up to 3 matching articles.",
        "input_schema": {"type": "object", "properties": {
            "query": {"type": "string", "minLength": 2, "description": "What to search for"}},
            "required": ["query"], "additionalProperties": False},
    },
    {
        "name": "refund_order",
        "description": "Issue a refund on an order. This moves money: use it only when the "
                       "business rules allow it.",
        "input_schema": {"type": "object", "properties": {
            "order_id": ORDER_ID,
            "amount_inr": {"type": "number", "exclusiveMinimum": 0,
                           "description": "Amount to refund, in rupees"},
            "method": {"type": "string", "enum": ["original_payment", "store_credit"],
                       "description": "Where the money goes"},
            "reason": {"type": "string", "minLength": 3, "description": "Short reason"}},
            "required": ["order_id", "amount_inr", "method", "reason"],
            "additionalProperties": False},
    },
    {
        "name": "update_address",
        "description": "Change the shipping address of an order. Only possible before it ships.",
        "input_schema": {"type": "object", "properties": {
            "order_id": ORDER_ID,
            "new_address": {"type": "string", "minLength": 10,
                            "description": "The full new address, including city and PIN code"}},
            "required": ["order_id", "new_address"], "additionalProperties": False},
    },
    {
        "name": "escalate_to_human",
        "description": "Create a ticket for the human support team, who contact the customer "
                       "within 24 hours.",
        "input_schema": {"type": "object", "properties": {
            "reason": {"type": "string", "enum": ["refund_over_limit", "customer_request",
                                                  "angry_customer", "tool_failure", "other"]},
            "summary": {"type": "string", "minLength": 10,
                        "description": "What happened and what the customer needs"},
            "order_id": ORDER_ID},
            "required": ["reason", "summary"], "additionalProperties": False},
    },
]

_SCHEMA_BY_NAME = {t["name"]: t["input_schema"] for t in TOOL_SCHEMAS}


# Strict mode supports only part of JSON Schema: no number limits, string lengths or patterns
# (found in Stage 4: the API returns 400 for "exclusiveMinimum"). Those rules are dropped from
# what strict mode sends; execute() and the Stage 4 clients still check the full schema.
STRICT_UNSUPPORTED = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
                      "minLength", "maxLength", "pattern"}


def _strip(schema):
    if isinstance(schema, dict):
        return {k: _strip(v) for k, v in schema.items() if k not in STRICT_UNSUPPORTED}
    if isinstance(schema, list):
        return [_strip(x) for x in schema]
    return schema


def tool_definitions(strict: bool = False) -> list[dict]:
    """The tool list sent to the API. strict=True makes the API guarantee the arguments' shape
    (fields, types, enums); the dropped rules (ID format, amount > 0) are checked in our code."""
    if not strict:
        return [dict(t) for t in TOOL_SCHEMAS]
    return [{**t, "input_schema": _strip(t["input_schema"]), "strict": True} for t in TOOL_SCHEMAS]


def execute(world: ShopWorld, name: str, args: dict) -> dict:
    """Run one tool call. Never raises: errors come back as is_error results, like a real API."""
    t0 = time.perf_counter()
    record = {"name": name, "args": args, "schema_valid": True, "is_error": False}
    try:
        if name not in _SCHEMA_BY_NAME:
            raise ToolError(f"Unknown tool '{name}'.")
        try:
            jsonschema.validate(args, _SCHEMA_BY_NAME[name])
        except jsonschema.ValidationError as e:
            record["schema_valid"] = False
            raise ToolError(f"Invalid arguments for {name}: {e.message}") from None
        record["result"] = getattr(world, name)(**args)
    except ToolError as e:
        record["is_error"] = True
        record["result"] = {"error": str(e)}
    record["latency_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    record["result_text"] = json.dumps(record["result"], ensure_ascii=False)
    return record
