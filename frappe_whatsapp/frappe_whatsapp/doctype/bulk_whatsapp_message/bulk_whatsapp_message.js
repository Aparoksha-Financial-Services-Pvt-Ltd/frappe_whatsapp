frappe.ui.form.on('Bulk WhatsApp Message', {
    refresh: function(frm) {
        if (frm.doc.docstatus === 0) {
            frm.add_custom_button(__('Download CSV Template'), function() {
                window.open('/api/method/frappe_whatsapp.utils.bulk_messaging.download_recipients_csv_template');
            }, __('CSV'));
            frm.add_custom_button(__('Import Recipients from CSV'), function() {
                frappe.prompt([
                    {
                        fieldname: 'file',
                        fieldtype: 'Attach',
                        label: __('CSV File'),
                        reqd: 1,
                        description: __('Header row required: mobile_number, name (optional), then one column per template variable in order. Use button_1 for a dynamic URL button. An optional campaign column sets the Campaign field.')
                    },
                    {
                        fieldname: 'country_code',
                        fieldtype: 'Data',
                        label: __('Country Code'),
                        description: __('Added in front of 10-digit numbers, e.g. 91. Leave empty if numbers already include it.')
                    },
                    {
                        fieldname: 'replace',
                        fieldtype: 'Check',
                        label: __('Replace existing recipients'),
                        default: 1
                    }
                ], function(values) {
                    frappe.call({
                        method: 'frappe_whatsapp.utils.bulk_messaging.import_recipients_from_csv',
                        args: { file_url: values.file, default_country_code: values.country_code },
                        freeze: true,
                        callback: function(r) {
                            if (!r.message) return;
                            frm.set_value('recipient_type', 'Individual');
                            if (values.replace) frm.clear_table('recipients');
                            (r.message.rows || []).forEach(function(row) {
                                frm.add_child('recipients', row);
                            });
                            frm.refresh_field('recipients');
                            if (r.message.campaign && frappe.meta.has_field(frm.doctype, 'campaign')) {
                                frm.set_value('campaign', r.message.campaign);
                            }
                            let msg = __('{0} recipient(s) imported', [(r.message.rows || []).length]);
                            if ((r.message.errors || []).length) {
                                msg += '<br><br>' + r.message.errors.slice(0, 20).join('<br>');
                            }
                            frappe.msgprint({ title: __('CSV Import'), message: msg, indicator: r.message.errors.length ? 'orange' : 'green' });
                        }
                    });
                }, __('Import Recipients from CSV'), __('Import'));
            }, __('CSV'));
        }

        // Add progress bar
        if(frm.doc.docstatus === 1 && frm.doc.status != 'Draft') {
            frm.add_custom_button(__('Check Progress'), function() {
                frappe.call({
                    method: 'frappe_whatsapp.utils.bulk_messaging.get_progress',
                    args: {
                        name: frm.doc.name
                    },
                    callback: function(r) {
                        if(r.message) {
                            let progress = r.message;
                            let html = `
                                <div class="progress" style="height: 20px;">
                                    <div class="progress-bar bg-success" role="progressbar" 
                                        style="width: ${progress.percent}%;" 
                                        aria-valuenow="${progress.percent}" 
                                        aria-valuemin="0" 
                                        aria-valuemax="100">
                                        ${Math.round(progress.percent)}%
                                    </div>
                                </div>
                                <div class="mt-2">
                                    <span class="badge badge-success">Sent: ${progress.sent}</span>
                                    <span class="badge badge-danger ml-2">Failed: ${progress.failed}</span>
                                    <span class="badge badge-warning ml-2">Queued: ${progress.queued}</span>
                                    <span class="badge badge-info ml-2">Total: ${progress.total}</span>
                                </div>
                            `;
                            
                            frappe.msgprint({
                                title: __('Message Progress'),
                                indicator: 'blue',
                                message: html
                            });
                        }
                    }
                });
            });
            
            // Add retry button
            frm.add_custom_button(__('Retry Failed Messages'), function() {
                frappe.call({
                    method: 'frappe_whatsapp.utils.bulk_messaging.retry_failed',
                    args: {
                        name: frm.doc.name
                    },
                    callback: function(r) {
                        if(r.message) {
                            frm.reload_doc();
                        }
                    }
                });
            }).addClass('btn-danger');
        }
    },
    validate: function(frm) {
        if(frm.doc.recipient_type == 'Individual' && (!frm.doc.recipients || frm.doc.recipients.length === 0)) {
            frappe.throw(__('Please add at least one recipient'));
            return false;
        }
        
        if(frm.doc.recipient_type == 'Recipient List' && !frm.doc.recipient_list) {
            frappe.throw(__('Please select a recipient list'));
            return false;
        }
        
        if(frm.doc.use_template && !frm.doc.template) {
            frappe.throw(__('Please select a template'));
            return false;
        }
        
        if(!frm.doc.use_template && !frm.doc.message_content) {
            frappe.throw(__('Please enter message content'));
            return false;
        }
        
        return true;
    }
});
