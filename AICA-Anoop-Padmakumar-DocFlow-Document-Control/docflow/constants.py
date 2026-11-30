"""Shared vocabulary."""

DOC_TYPES = {
    "invoice": "Supplier invoice",
    "credit_note": "Credit note",
    "purchase_order": "Purchase order",
    "payment_request": "Internal payment request",
    "memo": "Internal memo",
}

# Spec section 2: what document control checks at the desk before accepting a document.
ARRIVAL_CHECKS = {
    "invoice": ["Proper tax invoice", "PO number is mentioned", "Delivery order (DO) is attached"],
    "credit_note": ["Proper credit note", "References the original invoice"],
    "purchase_order": ["Properly issued and signed"],
    "payment_request": ["Signed by the authorising people"],
    "memo": ["Signed by the authorising people"],
}

REJECTION_CATEGORIES = [
    "Duplicate invoice",
    "Quality of material not acceptable",
    "Item submitted but later taken back",
    "Amount dispute",
    "Invoice exceeds PO value",
    "Wrong or missing information",
    "Other",
]

ATTACH_KINDS = {
    "grn": "Goods receipt note (GRN)",
    "do": "Delivery order (DO)",
    "grn_do": "GRN and DO together (one scan)",
    "site_transfer": "Site transfer note",
    "supporting": "Other supporting document",
}

STATE_LABELS = {
    "in_workflow": "In workflow",
    "in_package": "With its invoice",
    "rejected": "Rejected: with document control",
    "completed": "Completed",
    "closed": "Closed",
    "void": "Void (entered in error)",
}

PAYMENT_LABELS = {
    "pending_pdc": "Pending PDC",
    "pending_payment": "Pending payment",
    "paid": "Paid",
}

STEP_KINDS = {
    "stores": "Stores: link GRN to the invoice",
    "tick": "Check and tick (approve or reject)",
    "booking": "Accounts booking and payment route",
    "payment": "Payment tracking until paid",
}

DELETION_LABELS = {
    "retained": "Retained",
    "available": "Available for deletion",
    "disposal_approved": "Disposal approved",
    "disposed": "Disposed (files removed)",
}
