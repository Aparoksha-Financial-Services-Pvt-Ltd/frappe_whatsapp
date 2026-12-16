import json
import frappe
from frappe.utils import cint


@frappe.whitelist()
def get_progress(name):
    """Get progress for a bulk message"""
    doc = frappe.get_doc("Bulk WhatsApp Message", name)
    return doc.get_progress()

@frappe.whitelist()
def retry_failed(name):
    """Retry failed messages"""
    doc = frappe.get_doc("Bulk WhatsApp Message", name)
    doc.retry_failed()
    return True

@frappe.whitelist()
def import_recipients(list_name, doctype, mobile_field, name_field=None, filters=None, limit=None, data_fields=None):
    """Import recipients from a DocType"""
    if filters and isinstance(filters, str):
        filters = json.loads(filters)

    if data_fields and isinstance(data_fields, str):
        data_fields = json.loads(data_fields)
        
    doc = frappe.get_doc("WhatsApp Recipient List", list_name)
    count = doc.import_list_from_doctype(doctype, mobile_field, name_field, filters, limit, data_fields)
    doc.save()
    
    return count

MOBILE_HEADERS = ("mobile_number", "mobile", "phone", "phone_number", "number")
NAME_HEADERS = ("recipient_name", "name")


def parse_recipients_csv(content, default_country_code=None):
    """Parse CSV text into WhatsApp Recipient rows.

    Header row required. `mobile_number` (or mobile/phone) is mandatory,
    `name`/`recipient_name` is optional. Every other column goes into
    recipient_data in column order, so for a template with Unique variables
    the column order must match the template's variable order. Columns named
    button_1, button_2... feed dynamic URL buttons.
    """
    import csv
    import io
    import re

    if isinstance(content, bytes):
        content = content.decode("utf-8-sig", errors="replace")
    content = content.lstrip("﻿")

    reader = csv.DictReader(io.StringIO(content))
    if not reader.fieldnames:
        frappe.throw("The CSV file is empty")

    headers = {h: (h or "").strip().lower().replace(" ", "_") for h in reader.fieldnames}
    mobile_col = next((h for h, n in headers.items() if n in MOBILE_HEADERS), None)
    if not mobile_col:
        frappe.throw("CSV needs a header named mobile_number (or mobile / phone)")
    name_col = next((h for h, n in headers.items() if n in NAME_HEADERS), None)
    campaign_col = next((h for h, n in headers.items() if n == "campaign"), None)

    rows, errors, seen, campaigns = [], [], set(), set()
    for line_no, row in enumerate(reader, start=2):
        raw = (row.get(mobile_col) or "").strip()
        if not any((v or "").strip() for v in row.values() if v is not None):
            continue  # blank line

        number = re.sub(r"[\s\-()]", "", raw)
        if number.startswith("+"):
            number = number[1:]
        if default_country_code and len(number) == 10:
            number = f"{str(default_country_code).strip().lstrip('+')}{number}"
        if not number.isdigit() or not 8 <= len(number) <= 15:
            errors.append(f"Row {line_no}: invalid mobile number '{raw}'")
            continue
        if number in seen:
            errors.append(f"Row {line_no}: duplicate number {number} skipped")
            continue
        seen.add(number)

        if campaign_col and (row.get(campaign_col) or "").strip():
            campaigns.add(row[campaign_col].strip())

        # the campaign column belongs to the batch, not to the template variables
        data = {
            headers[h]: (v or "").strip()
            for h, v in row.items()
            if h not in (mobile_col, name_col, campaign_col) and h is not None
        }
        rows.append({
            "mobile_number": number,
            "recipient_name": (row.get(name_col) or "").strip() if name_col else "",
            "recipient_data": json.dumps(data),
        })

    campaign = None
    if len(campaigns) == 1:
        campaign = next(iter(campaigns))
    elif len(campaigns) > 1:
        errors.append(
            "Several campaigns found in the CSV (%s). Campaign was not set; use one campaign per batch."
            % ", ".join(sorted(campaigns))
        )

    return rows, errors, campaign


@frappe.whitelist()
def download_recipients_csv_template(variables=None):
    """Sample CSV for the Bulk WhatsApp Message import.

    `variables` is an optional comma separated list of template variable
    columns, e.g. "customer_name,amount,button_1".
    """
    extra = [v.strip() for v in (variables or "").split(",") if v.strip()] or ["var_1", "var_2", "button_1"]
    header = ["mobile_number", "name"] + extra
    sample = ["919876543210", "Sample Customer"] + [f"sample_{v}" for v in extra]
    frappe.response["filename"] = "bulk_whatsapp_recipients_template.csv"
    frappe.response["filecontent"] = ",".join(header) + "\n" + ",".join(sample) + "\n"
    frappe.response["type"] = "download"


@frappe.whitelist()
def import_recipients_csv_to_list(list_name, file_url, default_country_code=None, replace=1):
    """Fill a WhatsApp Recipient List from an uploaded CSV, in a background job.

    The rows never go through the browser, so large files (tens of thousands of
    numbers) are fine. Same idea as importing a list from a DocType.
    """
    frappe.has_permission("WhatsApp Recipient List", "write", list_name, throw=True)
    file_name = frappe.db.get_value("File", {"file_url": file_url}, "file_name") or ""
    if not file_name.lower().endswith(".csv"):
        frappe.throw("Please upload a .csv file")

    frappe.enqueue(
        "frappe_whatsapp.utils.bulk_messaging.run_csv_list_import",
        queue="long",
        timeout=3600,
        list_name=list_name,
        file_url=file_url,
        default_country_code=default_country_code,
        replace=cint(replace),
        user=frappe.session.user,
    )
    return True


def run_csv_list_import(list_name, file_url, default_country_code=None, replace=1, user=None):
    """Background job for import_recipients_csv_to_list."""
    title = "CSV Import"
    try:
        file_doc = frappe.get_doc("File", {"file_url": file_url})
        rows, errors, campaign = parse_recipients_csv(file_doc.get_content(), default_country_code)

        doc = frappe.get_doc("WhatsApp Recipient List", list_name)
        if replace:
            doc.set("recipients", [])
        for row in rows:
            doc.append("recipients", row)
        doc.save()
        frappe.db.commit()

        message = f"{len(rows)} recipient(s) imported into {list_name}."
        if errors:
            message += f"<br><br>{len(errors)} row(s) skipped:<br>" + "<br>".join(errors[:20])
        indicator = "orange" if errors else "green"
    except Exception:
        frappe.db.rollback()
        frappe.log_error(title=f"WhatsApp recipient list CSV import failed: {list_name}")
        message = "The CSV import failed. See Error Log for details."
        indicator = "red"

    frappe.publish_realtime(
        "msgprint",
        {"message": message, "title": title, "indicator": indicator},
        user=user or frappe.session.user,
    )


@frappe.whitelist()
def schedule_bulk_messages():
    """Background job to process bulk WhatsApp messages"""
    # Find queued bulk messages with recipient counts less than sent counts
    bulk_messages = frappe.get_all(
        "Bulk WhatsApp Message", 
        filters={
            "status": "Queued",
            "docstatus": 1
        },
        fields=["name", "recipient_count", "sent_count"]
    )
    
    for bulk in bulk_messages:
        # Skip if all messages have been sent
        if cint(bulk.sent_count) >= cint(bulk.recipient_count):
            frappe.db.set_value("Bulk WhatsApp Message", bulk.name, "status", "Completed")
            continue
            
        # Check for failed messages
        failed_count = frappe.db.count("WhatsApp Message", {
            "bulk_message_reference": bulk.name,
            "status": "Failed"
        })
        
        # If all messages are either sent or failed
        if cint(bulk.sent_count) - failed_count + cint(failed_count) >= cint(bulk.recipient_count):
            if failed_count > 0:
                frappe.db.set_value("Bulk WhatsApp Message", bulk.name, "status", "Partially Failed")
            else:
                frappe.db.set_value("Bulk WhatsApp Message", bulk.name, "status", "Completed")
