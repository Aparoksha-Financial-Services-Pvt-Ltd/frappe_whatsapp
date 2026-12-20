import re

import frappe


def execute(filters=None):
    filters = frappe._dict(filters or {})
    if not filters.campaign:
        frappe.throw("Please select a Campaign")
    return get_columns(), get_data(filters)


def get_columns():
    return [
        {"fieldname": "mobile_number", "label": "Mobile Number", "fieldtype": "Data", "width": 130},
        {"fieldname": "recipient_name", "label": "Name", "fieldtype": "Data", "width": 150},
        {"fieldname": "status", "label": "Delivery Status", "fieldtype": "Data", "width": 120},
        {"fieldname": "sent_on", "label": "Sent On", "fieldtype": "Datetime", "width": 160},
        {"fieldname": "status_updated_on", "label": "Last Status Update", "fieldtype": "Datetime", "width": 160},
        {"fieldname": "reply_count", "label": "Replies", "fieldtype": "Int", "width": 70},
        {"fieldname": "last_reply", "label": "Customer Reply", "fieldtype": "Small Text", "width": 300},
        {"fieldname": "last_reply_on", "label": "Reply On", "fieldtype": "Datetime", "width": 160},
        {"fieldname": "all_replies", "label": "All Replies", "fieldtype": "Small Text", "width": 400},
        {"fieldname": "message_id", "label": "Meta Message ID", "fieldtype": "Data", "width": 220},
        {"fieldname": "message", "label": "WhatsApp Message", "fieldtype": "Link", "options": "WhatsApp Message", "width": 140},
    ]


def clean_number(number):
    return re.sub(r"\D", "", number or "")


def get_data(filters):
    campaign = frappe.get_doc("Bulk WhatsApp Message", filters.campaign)

    sent = frappe.get_all(
        "WhatsApp Message",
        filters={"bulk_message_reference": campaign.name, "type": "Outgoing"},
        fields=["name", "to", "status", "creation", "modified", "message_id"],
        order_by="creation asc",
    )

    names = {}
    for r in campaign.get("recipients") or []:
        names[clean_number(r.mobile_number)] = r.recipient_name

    rows = {}
    for m in sent:
        number = clean_number(m.to)
        rows[number] = {
            "mobile_number": number,
            "recipient_name": names.get(number, ""),
            "status": m.status,
            "sent_on": m.creation,
            "status_updated_on": m.modified,
            "message_id": m.message_id,
            "message": m.name,
            "reply_count": 0,
            "last_reply": "",
            "last_reply_on": None,
            "replies": [],
        }

    # Individual campaigns: recipients with no WhatsApp Message row (send failed before an ID existed)
    for number, name in names.items():
        if number not in rows:
            rows[number] = {
                "mobile_number": number,
                "recipient_name": name,
                "status": "No message created",
                "reply_count": 0,
                "last_reply": "",
                "replies": [],
            }

    attach_replies(rows, sent, campaign)

    data = list(rows.values())
    if filters.status:
        data = [d for d in data if (d["status"] or "").lower() == filters.status.lower()]
    if filters.only_replied:
        data = [d for d in data if d["reply_count"]]

    for d in data:
        d["all_replies"] = "\n".join(
            f"[{frappe.utils.format_datetime(when)}] {text}" for text, when in d["replies"]
        )

    if filters.one_row_per_reply:
        expanded = []
        for d in data:
            if not d["replies"]:
                expanded.append(d)
                continue
            for text, when in d["replies"]:
                expanded.append({**d, "last_reply": text, "last_reply_on": when})
        data = expanded

    for d in data:
        d.pop("replies", None)
    return data


def attach_replies(rows, sent, campaign):
    """Match incoming messages to recipients.

    A reply made with WhatsApp's "reply" action carries the ID of our message
    (reply_to_message_id). It is counted for this campaign only when that ID
    belongs to one of this campaign's messages, so a number that is in two
    campaigns is not double counted. Messages that are not a reply to anything
    are matched by number and by time (after the campaign was created).
    """
    if not rows:
        return

    campaign_ids = {m.message_id: clean_number(m.to) for m in sent if m.message_id}

    incoming = frappe.get_all(
        "WhatsApp Message",
        filters={
            "type": "Incoming",
            "creation": [">=", campaign.creation],
            "from": ["in", list(rows.keys())],
        },
        fields=["from", "message", "content_type", "reply_to_message_id", "creation"],
        order_by="creation asc",
    )

    for msg in incoming:
        number = clean_number(msg["from"])
        if msg.reply_to_message_id:
            if msg.reply_to_message_id not in campaign_ids:
                continue  # a reply to some other message or campaign
            number = campaign_ids[msg.reply_to_message_id]
        row = rows.get(number)
        if not row:
            continue
        row["reply_count"] += 1
        text = msg.message or f"[{msg.content_type}]"
        row["last_reply"] = text
        row["last_reply_on"] = msg.creation
        row["replies"].append((text, msg.creation))
