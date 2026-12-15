import frappe
from frappe_whatsapp.testing import IntegrationTestCase

from frappe_whatsapp.frappe_whatsapp.report.bulk_whatsapp_responses.bulk_whatsapp_responses import (
    clean_number,
    get_columns,
)


class TestBulkWhatsAppResponsesReport(IntegrationTestCase):
    def test_get_columns(self):
        fields = [c["fieldname"] for c in get_columns()]
        for f in ("mobile_number", "status", "last_reply", "reply_count", "message_id"):
            self.assertIn(f, fields)

    def test_clean_number(self):
        self.assertEqual(clean_number("+91 98765-43210"), "919876543210")
        self.assertEqual(clean_number(None), "")
