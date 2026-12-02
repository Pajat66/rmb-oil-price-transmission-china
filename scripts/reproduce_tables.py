"""Reconstruct editable spreadsheets from the deposited table cells."""
import argparse
from datetime import datetime
import gzip
import json
from math import isclose
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font


ROOT=Path(__file__).resolve().parents[1]


def cells(workbook):
    for sheet in workbook:
        yield sheet.title, {(c.row,c.column): c.value for row in sheet.iter_rows()
                            for c in row if c.value is not None}


def compare(source, restored):
    with_source=load_workbook(source, read_only=True)
    with_restored=load_workbook(restored, read_only=True)
    count=0
    try:
        for (s,a),(t,b) in zip(cells(with_source),cells(with_restored),strict=True):
            assert s==t and a.keys()==b.keys(),(source,s,t)
            for position,value in a.items():
                actual=b[position]
                if isinstance(value,float):
                    assert isinstance(actual,(int,float)) and isclose(value,actual,rel_tol=2e-15,abs_tol=0),(source,s,position)
                else:
                    assert type(value) is type(actual) and value==actual,(source,s,position)
            count+=len(a)
    finally:
        with_source.close()
        with_restored.close()
    return count


def main(out):
    out.mkdir(parents=True)
    with gzip.open(ROOT/"tables/table_cells.json.gz","rt",encoding="utf-8") as raw:
        matrix=json.load(raw)
    total=0
    for name,tables in matrix.items():
        workbook=Workbook()
        workbook.remove(workbook.active)
        for sheet,rows in tables:
            ws=workbook.create_sheet(sheet)
            ws.freeze_panes="B2"
            for row,entries in rows:
                for column,token in entries:
                    value=datetime.fromisoformat(token["datetime"]) if isinstance(token,dict) else token
                    cell=ws.cell(row,column,value)
                    if isinstance(value,str) and value.startswith("="):
                        cell.data_type="s"
                    if row<=2:
                        cell.font=Font(name="Arial",bold=row==1)
                        cell.alignment=Alignment(wrap_text=False,vertical="top")
            ws.row_dimensions[1].height=24
            for column in range(1,ws.max_column+1):
                ws.column_dimensions[ws.cell(1,column).column_letter].width=28
        dest=out/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        workbook.save(dest)
        total+=compare(ROOT/name,dest)
    print(f"{len(matrix)} workbooks, {total:,} restored cells verified.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True,help="A new output directory")
    main(parser.parse_args().output.resolve())

