from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from datetime import date as date_type

from db import supabase_admin

router = APIRouter()


class TransactionCreate(BaseModel):
    user_id:       str
    date:          str            # YYYY-MM-DD
    amount:        float
    type:          str            # debit | credit
    merchant:      str | None = None
    category:      str | None = "other"
    bank:          str | None = None
    account_last4: str | None = None


class TransactionUpdate(BaseModel):
    merchant:  str | None = None
    category:  str | None = None
    flagged:   bool | None = None


@router.get("/{user_id}")
def list_transactions(
    user_id:   str,
    from_date: str | None = None,
    to_date:   str | None = None,
    category:  str | None = None,
    type:      str | None = None,
    limit:     int        = 50,
    offset:    int        = 0,
):
    query = (
        supabase_admin.table("transactions")
        .select("*")
        .eq("user_id", user_id)
        .order("date", desc=True)
    )
    if from_date: query = query.gte("date", from_date)
    if to_date:   query = query.lte("date", to_date)
    if category:  query = query.eq("category", category)
    if type:      query = query.eq("type", type)

    rows = query.range(offset, offset + limit - 1).execute().data
    return {"transactions": rows, "count": len(rows)}


@router.post("/")
def create_transaction(txn: TransactionCreate):
    row = supabase_admin.table("transactions").insert(txn.model_dump()).execute()
    return {"transaction": row.data[0] if row.data else None}


@router.patch("/{txn_id}")
def update_transaction(txn_id: str, body: TransactionUpdate):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    row = supabase_admin.table("transactions").update(updates).eq("id", txn_id).execute()
    return {"transaction": row.data[0] if row.data else None}


@router.delete("/{txn_id}")
def delete_transaction(txn_id: str):
    supabase_admin.table("transactions").delete().eq("id", txn_id).execute()
    return {"status": "deleted"}


@router.get("/{user_id}/flagged")
def flagged_transactions(user_id: str):
    rows = (
        supabase_admin.table("transactions")
        .select("*")
        .eq("user_id", user_id)
        .eq("flagged", True)
        .order("date", desc=True)
        .execute()
        .data
    )
    return {"transactions": rows, "count": len(rows)}
