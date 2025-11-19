import frappe


def before_install():
    """Add custom field to Salary Slip on app install"""
    if not frappe.db.exists("Custom Field", "Salary Slip-custom_extra_field"):
        frappe.get_doc(
            {
                "doctype": "Custom Field",
                "dt": "Salary Slip",
                "fieldname": "overtime_working_hours",
                "label": "Overtime Working Hours",
                "fieldtype": "Float",
                "insert_after": "total_working_hours",
                "read_only": 1,
                "default": "0",
            }
        ).insert()
        frappe.db.commit()


def before_uninstall():
    """Remove custom field when app is uninstalled"""
    if frappe.db.exists("Custom Field", "Salary Slip-custom_extra_field"):
        frappe.delete_doc("Custom Field", "Salary Slip-custom_extra_field")
        frappe.db.commit()
