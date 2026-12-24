"""Shared dataset view for paged reads, downloads and confirmed transfers."""

import json
from typing import Literal

from fastapi import HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app import db, itemquery


class View(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: str = Field(default="", max_length=60)
    match: Literal["contains", "equals", "empty", "present"] = "contains"
    value: str = Field(default="", max_length=300)
    sort: str = Field(default="", max_length=60)
    direction: Literal["asc", "desc"] = "asc"
    numeric: bool = False  # sort by the number in a cell (1,512.50 after 137.50), not as text
    selected: list[int] = Field(default_factory=list, max_length=100)

    def query(self, run_id, search, columns):
        if any(key and key not in columns for key in (self.field, self.sort)):
            raise HTTPException(422, "Choose a column from this run.")
        if not self.field and (self.value or self.match != "contains"):
            raise HTTPException(422, "Choose a filter column.")
        where, params = db.item_filter(run_id, search)
        if self.selected:
            if any(i < 1 or i >= 2**63 for i in self.selected):
                raise HTTPException(422, "Invalid row selection.")
            where += " AND id IN (" + ",".join("?" for _ in self.selected) + ")"
            params.extend(self.selected)
        cell = "COALESCE((SELECT CAST(value AS TEXT) FROM json_each(items.data) WHERE key=?), '')"
        if self.field:
            params.append(self.field)
            if self.match in ("empty", "present"):
                where += f" AND trim({cell}, char(9,10,11,12,13,32)) " + ("= ''" if self.match == "empty" else "<> ''")
            else:
                where += (f" AND instr(lower({cell}), lower(?)) > 0" if self.match == "contains"
                          else f" AND {cell} = ? COLLATE NOCASE")
                params.append(self.value)
        order, order_params = "id", []
        if self.sort and self.numeric:
            order, order_params = itemquery.order_by(self.sort, self.direction, numeric=True)
        elif self.sort:
            order = cell + " COLLATE NOCASE " + ("DESC" if self.direction == "desc" else "ASC") + ", id"
            order_params = [self.sort]
        return where, params, order, order_params

    def page(self, run_id, search, columns, offset, limit):
        where, params, order, order_params = self.query(run_id, search, columns)
        with db.connect() as conn:
            conn.execute("BEGIN")
            total = conn.execute(f"SELECT COUNT(*) FROM items WHERE {where}", params).fetchone()[0]
            args = params + order_params + [limit, offset]
            rows = conn.execute(f"SELECT id, data FROM items WHERE {where} ORDER BY {order} LIMIT ? OFFSET ?", args).fetchall()
        return {"columns": columns, "total": total, "ids": [r[0] for r in rows],
                "rows": [json.loads(r[1]) for r in rows]}

    def completeness(self, run_id, search, columns):
        where, params, _, _ = self.query(run_id, search, columns)
        present = dict.fromkeys(columns, 0)
        total = 0
        with db.connect() as conn:
            for record in conn.execute(f"SELECT data FROM items WHERE {where}", params):
                total += 1
                for key, value in json.loads(record[0]).items():
                    if key in present and value is not None and str(value).strip(" \t\n\r\v\f"):
                        present[key] += 1
        return {"total": total, "columns": [
            {"name": key, "present": count, "missing": total - count}
            for key, count in present.items()]}

    def stream(self, run_id, search, columns):
        where, params, order, order_params = self.query(run_id, search, columns)
        if not self.field and not self.selected and not self.sort:
            return db.iter_items(run_id, search)
        params.extend(order_params)

        def rows():
            with db.connect() as conn:
                for row in conn.execute(f"SELECT data FROM items WHERE {where} ORDER BY {order}", params):
                    yield json.loads(row[0])
        return rows()


def options(field: str = Query("", max_length=60), match: Literal["contains", "equals", "empty", "present"] = "contains",
            value: str = Query("", max_length=300), sort: str = Query("", max_length=60),
            direction: Literal["asc", "desc"] = "asc", numeric: bool = False,
            selected: list[int] | None = Query(None, max_length=100)):
    return View(field=field, match=match, value=value, sort=sort, direction=direction, numeric=numeric,
                selected=selected or [])
