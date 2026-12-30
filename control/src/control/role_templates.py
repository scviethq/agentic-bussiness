"""Mẫu vai trò để BA chọn rồi sửa. `access`: loại phân hệ → mức quyền; chỉ gắn vào phân hệ mà doanh nghiệp có."""

ROLE_TEMPLATES = [
    {"key": key, "label": label, "scope": scope, "source_module_type": home, "access": access, "duties": duties}
    for key, label, scope, home, access, duties in [
        ("group_leader", "Lãnh đạo nhóm công ty", "group", None, {"accounting": "read", "sales": "read", "inventory": "read"}, []),
        ("company_director", "Giám đốc công ty", "company", None, {"accounting": "read", "sales": "read", "inventory": "read"}, []),
        ("department_head", "Trưởng phòng", "unit", None, {"sales": "read", "crm": "read"}, []),
        ("staff", "Nhân viên", "own", None, {}, []),
        ("sales_rep", "Nhân viên kinh doanh", "own", "sales", {"sales": "write", "crm": "write", "inventory": "read"},
         [("Thăm đại lý theo lịch", "crm", True)]),
        ("sales_admin", "Sale admin", "unit", "sales", {"sales": "write", "crm": "read", "inventory": "read"},
         [("Nhập đơn từ đại lý", "sales", True)]),
        ("storekeeper", "Thủ kho", "assigned", "inventory", {"inventory": "write", "sales": "read"}, []),
        ("foreman", "Quản đốc", "assigned", "manufacturing", {"manufacturing": "write", "inventory": "read"}, []),
        ("planner", "Kế hoạch sản xuất", "company", "manufacturing", {"manufacturing": "write", "inventory": "read"},
         [("Lập lịch sản xuất tuần", "manufacturing", True)]),
        ("chief_accountant", "Kế toán trưởng", "company", "accounting", {"accounting": "write", "sales": "read", "inventory": "read"},
         [("Rà công nợ quá hạn", "accounting", False)]),
        ("warranty_lead", "Trưởng bảo hành", "unit", "warranty", {"warranty": "write", "crm": "read"}, []),
        ("customer_care", "Nhân viên chăm sóc khách hàng", "own", "crm", {"crm": "write", "sales": "read"}, []),
        ("buyer", "Nhân viên mua hàng", "company", "purchasing", {"purchasing": "write", "inventory": "read"}, []),
        ("hr_specialist", "Chuyên viên nhân sự", "company", "hr", {"hr": "write"}, []),
        ("asset_manager", "Quản lý tài sản", "company", "assets", {"assets": "write"}, []),
    ]
]
