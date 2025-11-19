import frappe
from frappe.utils import flt
from datetime import timedelta

def calculate_timesheet_hours(doc, method=None):
    """
    Runs before save on Salary Slip.
    Calculates total working hours, overtime,
    applies overtime earning component automatically,
    AND updates gross_pay + gross_year_to_date.
    """

    total_hours = 0
    total_overtime = 0

    # ---------------------------------------------
    # 1️⃣ Fetch Employee Default Shift
    # ---------------------------------------------
    shift_name = frappe.db.get_value("Employee", doc.employee, "default_shift")
    if not shift_name:
        frappe.throw(f"Default Shift is not set for employee {doc.employee}")

    shift = frappe.get_doc("Shift Type", shift_name)

    # Handle shift crossing midnight
    if shift.end_time < shift.start_time:
        diff_seconds = (shift.end_time + timedelta(days=1) - shift.start_time).total_seconds()
    else:
        diff_seconds = (shift.end_time - shift.start_time).total_seconds()

    STANDARD_HOURS_PER_DAY = diff_seconds / 3600

    # ---------------------------------------------
    # 2️⃣ Loop Through Timesheets
    # ---------------------------------------------
    for sheet in doc.get("timesheets") or []:

        wh = flt(sheet.working_hours or 0)
        if wh <= 0:
            continue

        if wh > STANDARD_HOURS_PER_DAY:
            ot = wh - STANDARD_HOURS_PER_DAY
            total_overtime += ot
            total_hours += STANDARD_HOURS_PER_DAY
        else:
            total_hours += wh

    doc.total_working_hours = total_hours
    doc.overtime_working_hours = total_overtime

    if total_overtime <= 0:
        return

    # ---------------------------------------------
    # 3️⃣ Salary Structure (Already Available)
    # ---------------------------------------------
    if not doc.salary_structure:
        frappe.throw("Salary Structure is not set on the Salary Slip.")

    structure = frappe.get_doc("Salary Structure", doc.salary_structure)

    # ---------------------------------------------
    # 4️⃣ Find OT Component
    # ---------------------------------------------
    overtime_component = None
    for comp in structure.earnings:
        if comp.salary_component.lower() in ["ot", "overtime", "overtime pay"]:
            overtime_component = comp
            break

    if not overtime_component:
        frappe.msgprint(f"No overtime component found in Salary Structure for {doc.employee}")
        return

    # ---------------------------------------------
    # 5️⃣ Calculate OT Amount
    # ---------------------------------------------
    amount = 0

    # A) Formula-based OT
    if getattr(overtime_component, "amount_based_on_formula", 0) or \
       getattr(overtime_component, "is_formula_based", 0):

        formula = overtime_component.formula or ""

        amount = frappe.safe_eval(
            formula,
            {
                "hour_rate": structure.hour_rate or 0,
                "overtime_working_hours": total_overtime,
                "overtime_hours": total_overtime,
                "base": structure.hour_rate or 0,
                "total_working_hours": total_hours,
                "employee": doc.employee
            }
        )

    # B) Fixed Amount per Hour
    elif flt(overtime_component.amount) > 0:
        amount = flt(overtime_component.amount) * total_overtime

    # C) Fallback — Use Salary Structure Hour Rate
    else:
        hourly_rate = structure.hour_rate or 0
        amount = hourly_rate * total_overtime

    # ---------------------------------------------
    # 6️⃣ Insert OT Earning Component
    # ---------------------------------------------
    row = doc.append("earnings", {})
    row.salary_component = overtime_component.salary_component
    row.amount = amount
    row.default_amount = amount
    row.db_update = False

    # ---------------------------------------------
    # 7️⃣ UPDATE gross_pay and gross_year_to_date
    # ---------------------------------------------
    # gross_pay = sum of all earnings - before tax etc.
    total_earnings = 0
    for e in doc.earnings:
        total_earnings += flt(e.amount)

    doc.gross_pay = total_earnings

    # For YTD → fetch previous slips of same employee
    prev_ytd = frappe.db.sql(
        """
        SELECT SUM(gross_pay) FROM `tabSalary Slip`
        WHERE employee=%s AND docstatus=1 AND start_date < %s
        """,
        (doc.employee, doc.start_date),
    )[0][0] or 0

    doc.gross_year_to_date = flt(prev_ytd) + flt(doc.gross_pay)