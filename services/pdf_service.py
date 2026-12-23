import json
from datetime import datetime


def _safe_ascii(text: str) -> str:
    if text is None:
        return ""
    s = str(text)
    replacements = {
        "\u2014": "--",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u20b9": "INR ",
        "\u00a0": " ",
    }
    for k, v in replacements.items():
        s = s.replace(k, v)
    return s.encode("latin-1", errors="replace").decode("latin-1")


def _pdf_escape(text: str) -> str:
    s = _safe_ascii(text)
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_text(text: str, max_chars: int = 88) -> list[str]:
    lines: list[str] = []
    for raw_para in str(text or "").splitlines() or [""]:
        para = raw_para.strip()
        if not para:
            lines.append("")
            continue
        words = para.split(" ")
        cur = ""
        for w in words:
            if not cur:
                cur = w
            elif len(cur) + 1 + len(w) <= max_chars:
                cur += " " + w
            else:
                lines.append(cur)
                cur = w
            while len(cur) > max_chars:
                lines.append(cur[:max_chars])
                cur = cur[max_chars:]
        if cur:
            lines.append(cur)
    return lines or [""]


def _fmt_date(val) -> str:
    if not val:
        return "Not specified"
    if isinstance(val, datetime):
        return val.strftime("%d %b %Y")
    s = str(val)
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt.strftime("%d %b %Y")
    except Exception:
        return s[:16]


def generate_contract_pdf(contract_data: dict) -> bytes:
    """
    Generate a standards-compliant multi-page PDF 1.4 document for a contract version.
    Pure Python implementation with exact xref byte offsets and Helvetica typography.
    """
    page_w = 595
    page_h = 842
    margin_x = 48
    top_y = 792
    bottom_y = 54

    pages_ops: list[list[str]] = [[]]
    y = top_y

    def new_page():
        nonlocal y
        pages_ops.append([])
        y = top_y

    def ensure_space(needed: float):
        if y - needed < bottom_y:
            new_page()

    def draw_text(x: float, y_pos: float, text: str, font: str = "F1", size: int = 10, color=(0.12, 0.14, 0.16)):
        r, g, b = color
        pages_ops[-1].append(
            f"BT /{font} {size} Tf {r:.3f} {g:.3f} {b:.3f} rg 1 0 0 1 {x:.1f} {y_pos:.1f} Tm ({_pdf_escape(text)}) Tj ET"
        )

    def draw_rule(y_pos: float, color=(0.86, 0.88, 0.90)):
        r, g, b = color
        pages_ops[-1].append(f"{r:.3f} {g:.3f} {b:.3f} RG 0.6 w {margin_x} {y_pos:.1f} m {page_w - margin_x} {y_pos:.1f} l S")

    def add_section(heading: str, body_lines: list[str], spacing_after: float = 10):
        nonlocal y
        ensure_space(38)
        draw_text(margin_x, y, heading, font="F2", size=11, color=(0.04, 0.35, 0.24))
        y -= 6
        draw_rule(y)
        y -= 14
        for line in body_lines:
            wrapped = _wrap_text(line, 90)
            for wl in wrapped:
                ensure_space(16)
                draw_text(margin_x, y, wl, font="F1", size=9.5, color=(0.18, 0.20, 0.22))
                y -= 13.5
        y -= spacing_after

    client_info = contract_data.get("client_details") or {}
    freelancer_info = contract_data.get("freelancer_details") or {}
    milestones = contract_data.get("milestones") or []
    acceptances = contract_data.get("acceptances") or []
    currency = contract_data.get("currency") or "INR"
    total_price = float(contract_data.get("total_price") or 0)

    # Document Header
    draw_text(margin_x, y, "FREELANCE SERVICE AGREEMENT", font="F2", size=16, color=(0.06, 0.09, 0.12))
    y -= 18
    draw_text(
        margin_x,
        y,
        f"Contract #{contract_data.get('contract_id')}  |  Version v{contract_data.get('version_number')}  |  Status: {str(contract_data.get('status', '')).replace('_', ' ').title()}",
        font="F1",
        size=9.5,
        color=(0.35, 0.38, 0.42),
    )
    y -= 14
    draw_text(
        margin_x,
        y,
        f"Project: {contract_data.get('project_title', 'Project')}  |  Generated: {_fmt_date(contract_data.get('created_at'))}",
        font="F1",
        size=9.5,
        color=(0.35, 0.38, 0.42),
    )
    y -= 10
    draw_rule(y, color=(0.04, 0.55, 0.37))
    y -= 18

    add_section(
        "1. Contracting Parties",
        [
            f"Client: {client_info.get('name', 'Client')} ({client_info.get('email', 'N/A')})"
            + (f" - {client_info.get('company_name')}" if client_info.get("company_name") else ""),
            f"Client Location: {client_info.get('location') or 'Not specified'}",
            f"Freelancer: {freelancer_info.get('name', 'Freelancer')} ({freelancer_info.get('email', 'N/A')})"
            + (f" - {freelancer_info.get('title')}" if freelancer_info.get("title") else ""),
            f"Freelancer Location: {freelancer_info.get('location') or 'Not specified'}",
        ],
    )

    add_section(
        "2. Project Scope & Deliverables",
        [
            f"Scope Summary: {contract_data.get('scope_summary', '')}",
            f"Deliverables: {contract_data.get('deliverables', '')}",
        ],
    )

    add_section(
        "3. Commercial Terms, Timeline & Payment Arrangement",
        [
            f"Total Agreed Price: {currency} {total_price:,.2f}",
            f"Estimated Start Date: {_fmt_date(contract_data.get('estimated_start_date'))}",
            f"Completion Deadline: {_fmt_date(contract_data.get('completion_deadline'))}",
            f"Payment Arrangement: {contract_data.get('payment_arrangement', '')}",
        ]
        + (
            [f"Revision Policy: {contract_data['revision_policy']}"]
            if (contract_data.get("revision_policy") or "").strip()
            else []
        ),
    )

    # Milestones
    milestone_lines = []
    for idx, ms in enumerate(milestones, start=1):
        amt = float(ms.get("amount") or 0)
        due = _fmt_date(ms.get("due_date") or ms.get("deadline"))
        milestone_lines.append(
            f"{idx}. {ms.get('title', 'Milestone')}  |  {currency} {amt:,.2f}  |  Due: {due}"
        )
        if ms.get("deliverables") or ms.get("description"):
            milestone_lines.append(f"   Deliverables: {ms.get('deliverables') or ms.get('description')}")
    if not milestone_lines:
        milestone_lines.append("No milestones specified.")
    add_section("4. Agreed Milestone Schedule", milestone_lines)

    add_section("5. Cancellation & Dispute Provisions", [contract_data.get("cancellation_terms", ""), contract_data.get("dispute_terms", "")])
    add_section("6. Ownership & Transfer of Deliverables", [contract_data.get("ip_ownership_terms", "")])
    add_section("7. Confidentiality Terms", [contract_data.get("confidentiality_terms", "")])

    if contract_data.get("additional_terms"):
        add_section("8. Additional Terms", [contract_data.get("additional_terms")])

    acc_lines = [contract_data.get("acceptance_mechanism_note", "")]
    if acceptances:
        for a in acceptances:
            acc_lines.append(
                f"* {str(a.get('role', '')).title()} ({a.get('user_name', 'User')} #{a.get('user_id')}): "
                f"{str(a.get('status', '')).upper()} on {_fmt_date(a.get('accepted_at'))} for Contract v{contract_data.get('version_number')}"
            )
    else:
        acc_lines.append("No party acceptances recorded on this version yet.")
    add_section("9. Platform Acceptance Record & Disclosure", acc_lines)

    # Add page footers
    total_pages = len(pages_ops)
    for idx, ops in enumerate(pages_ops, start=1):
        footer = f"Contract #{contract_data.get('contract_id')} v{contract_data.get('version_number')}  --  Page {idx} of {total_pages}"
        ops.append(
            f"BT /F1 8 Tf 0.500 0.530 0.560 rg 1 0 0 1 {margin_x} 28 Tm ({_pdf_escape(footer)}) Tj ET"
        )

    # Assemble PDF objects
    objects: list[bytes] = []
    # 1: Catalog, 2: Pages, 3: F1 Helvetica, 4: F2 Helvetica-Bold
    page_obj_ids = []
    next_id = 5
    for _ in pages_ops:
        page_obj_ids.append((next_id, next_id + 1))
        next_id += 2

    kids_str = " ".join(f"{pid} 0 R" for pid, _ in page_obj_ids)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [ {kids_str} ] /Count {len(page_obj_ids)} >>".encode("latin-1"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    for (pid, cid), ops in zip(page_obj_ids, pages_ops):
        stream = "\n".join(ops).encode("latin-1")
        page_dict = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w} {page_h}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {cid} 0 R >>"
        ).encode("latin-1")
        content_obj = b"<< /Length " + str(len(stream)).encode("latin-1") + b" >>\nstream\n" + stream + b"\nendstream"
        objects.append(page_dict)
        objects.append(content_obj)

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("latin-1"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)
