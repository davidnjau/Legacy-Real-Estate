def charge_category_for(charge_type, description="", metadata=None):
    normalized_type = str(charge_type or "").strip().lower()
    normalized_description = str(description or "").strip().lower()
    metadata = metadata if isinstance(metadata, dict) else {}

    if normalized_type == "rent":
        return "base_rent"
    if normalized_type == "recurring":
        return "fixed_utility"
    if normalized_type in {"utility", "water"}:
        return "metered_water"
    if normalized_type == "deposit":
        deposit_type = str(metadata.get("deposit_type") or "").lower()
        if deposit_type in {"security", "security_deposit"}:
            return "security_deposit"
        if "security" in normalized_description:
            return "security_deposit"
        if "deposit" in normalized_description:
            return "utility_deposit"
        if deposit_type in {"utility", "utility_deposit"} or any(
            utility in normalized_description for utility in ("water", "utility", "garbage")
        ):
            return "utility_deposit"
        return "security_deposit"
    if normalized_type in {"fee", "letting_fee"}:
        return "letting_fee"
    if normalized_type in {"penalty", "late_fee"}:
        return "late_penalty"
    return "other"
