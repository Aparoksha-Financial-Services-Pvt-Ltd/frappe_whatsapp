frappe.query_reports["Bulk WhatsApp Responses"] = {
    "filters": [
        {
            "fieldname": "campaign",
            "label": __("Campaign"),
            "fieldtype": "Link",
            "options": "Bulk WhatsApp Message",
            "reqd": 1,
            "get_query": function() {
                return { filters: { docstatus: 1 } };
            }
        },
        {
            "fieldname": "status",
            "label": __("Delivery Status"),
            "fieldtype": "Select",
            "options": "\nQueued\nsent\ndelivered\nread\nfailed\nNo message created"
        },
        {
            "fieldname": "only_replied",
            "label": __("Only with customer reply"),
            "fieldtype": "Check"
        },
        {
            "fieldname": "one_row_per_reply",
            "label": __("One row per reply"),
            "fieldtype": "Check"
        }
    ]
};
