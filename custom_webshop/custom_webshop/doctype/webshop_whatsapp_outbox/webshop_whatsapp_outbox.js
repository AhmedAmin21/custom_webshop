frappe.ui.form.on("Webshop WhatsApp Outbox", {
	refresh(frm) {
		if (!frm.is_new() && frm.doc.status !== "Sent") {
			frm.add_custom_button(__("Retry Send Now"), () => {
				frappe.call({
					method: "custom_webshop.api.services.retry_whatsapp_outbox",
					args: { outbox_name: frm.doc.name },
					freeze: true,
					freeze_message: __("Retrying WhatsApp delivery..."),
					callback(r) {
						if (r.message && r.message.sent) {
							frappe.show_alert({ message: __("WhatsApp message sent successfully."), indicator: "green" });
						} else {
							frappe.show_alert({
								message: (r.message && r.message.error) || __("Retry failed — check Last Error."),
								indicator: "red",
							});
						}
						frm.reload_doc();
					},
				});
			}).addClass("btn-primary");
		}
	},
});

