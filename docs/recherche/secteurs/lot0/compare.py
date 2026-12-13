"""Compare V2 table values to the original rounded outputs for US and Europe."""

import csv
import re
import sys
from pathlib import Path


def compare(document: Path, folder: Path):
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["region", "table", "strategy", "metric", "v2", "replay", "delta"])
    aliases = {
        "C2_Bot3": "C2_Composite_Blend_Bot3",
        "S1_Bot3": "S1_Momentum_RS_Bot3",
        "REAL_STOXX_EUROPE600": "REAL_STOXX_EUROPE600_INDEX",
    }
    for region, sections in (("US", ["4.1", "5.1"]), ("EU", ["4.2", "5.3"])):
        rows = {}
        for group in ("ew1", "ew2", "cap"):
            with (folder / f"{region}_{group}.csv").open() as stream:
                rows.update({r["strategy"]: r for r in csv.DictReader(stream)})
        for section in sections:
            body = document.read_text().split("### " + section + " ")[1].split("\n#")[0]
            for line in body.splitlines():
                if not line.startswith("|") or "`" not in line:
                    continue
                name = line.split("`")[1]
                row = rows[aliases.get(name, name)]
                fields = ["IS_cagr", "VAL_cagr", "OOS_cagr", "OOS_ex"]
                if section.startswith("5"):
                    fields += [
                        "OOS_ir",
                        "FULL_cagr",
                        "FULL_ex",
                        "tot_ret%",
                        "vol",
                        "FULL_sh",
                        "sortino",
                        "FULL_mdd",
                        "calmar",
                        "FULL_ir",
                        "max_UW",
                        "max_OW",
                        "turn",
                    ]
                else:
                    fields += [
                        "FULL_cagr",
                        "FULL_ex",
                        "FULL_ir",
                        "FULL_sh",
                        "FULL_mdd",
                        "turn",
                    ]
                if name.startswith(("REAL", "BM_")):
                    fields = [
                        f
                        for f in fields
                        if not f.endswith(("_ex", "_ir", "_UW", "_OW"))
                    ]
                values = re.findall(
                    r"[+-]?\d+(?:,\d+)?", "|".join(line.split("|")[2:]).replace(" ", "")
                )
                for field, number in zip(fields, values, strict=True):
                    value = float(number.replace(",", "."))
                    actual = float(row[field])
                    writer.writerow(
                        [
                            region,
                            section,
                            name,
                            field,
                            value,
                            actual,
                            round(actual - value, 4),
                        ]
                    )


if __name__ == "__main__":
    compare(Path(sys.argv[1]), Path(sys.argv[2]))
