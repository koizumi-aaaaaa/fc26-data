import json
import tempfile
import unittest
from pathlib import Path
from fc26_export import decode_tables, export_rows, write_export, RATINGS

class ExportTests(unittest.TestCase):
    def test_invalid_save(self):
        with self.assertRaises(ValueError):
            decode_tables(b"invalid")
        with self.assertRaises(ValueError):
            decode_tables(b"FBCHUNKS")

    def test_public_export(self):
        def player(pid,ovr,pot):
            return {**{k:50 for k in RATINGS.values()}, "ykFq":pid,
                    "UERs":ovr-1,"mpuH":pot-1,"tHlO":1,"QCfa":2,"Vqpv":2,
                    "enmm":7,"WVIU":155000,"ypBQ":50,"qvmK":2037,"wZQU":14}
        tables={
            "CZUM":[player(1,90,95),player(2,60,91),player(3,70,88)],
            "lyxL":[{"mCXg":10,"AUsv":"Club"},{"mCXg":20,"AUsv":"Youth Squad"}],
            "RrqT":[{"mCXg":10,"ykFq":1},{"mCXg":20,"ykFq":2}],
            "TcEm":[{"ykFq":1}],"IOmq":[{"ykFq":2},{"ykFq":3}],
            "DvsP":[{"mCXg":10,"ykFq":1,"cmGX":1000}],
            "TtHG":[{"ykFq":1,"Amxm":91,"Xxmh":8}],
        }
        tid, name, rows=export_rows(tables,aliases={"1":"先輩"})
        self.assertEqual(tid,10)
        self.assertEqual([p["player_id"] for p in rows],[1,2])
        self.assertEqual(rows[0]["annualized_wage"],52000)
        self.assertEqual(rows[0]["logged_minutes"],90)
        self.assertEqual(rows[1]["scouting_report"],"先輩に並ぶかもしれない")
        self.assertIsNone(rows[1]["weekly_wage"])
        self.assertTrue(all("potential" not in p and "mpuH" not in p for p in rows))
        with tempfile.TemporaryDirectory() as d:
            write_export(Path(d),tid,name,rows)
            public=json.loads((Path(d)/"players.json").read_text(encoding="utf-8"))
            self.assertEqual(public["players"],rows)
            header=(Path(d)/"players.csv").read_text(encoding="utf-8-sig").splitlines()[0]
            self.assertNotIn("potential",header)
            self.assertNotIn("mpuH",header)

if __name__=="__main__":
    unittest.main()
